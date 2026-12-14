CREATE INDEX branch_names ON branches(name);
CREATE INDEX fleet ON cars(branch_id, is_active);
CREATE INDEX vehicle_models ON cars(model_id);
CREATE INDEX booking_windows ON reservations(car_id, starts_at, ends_at);
CREATE INDEX customer_bookings ON reservations(customer_id, starts_at);
CREATE INDEX branch_bookings ON reservations(branch_id, starts_at);
CREATE INDEX review_queue ON reservations(starts_at) WHERE review_required;
CREATE INDEX rental_history ON rentals(car_id);
CREATE UNIQUE INDEX one_open_rental ON rentals(car_id) WHERE returned_at IS NULL;
CREATE INDEX open_deadlines ON rentals(due_at) WHERE returned_at IS NULL;
CREATE INDEX pickups ON rentals(picked_up_at);
CREATE INDEX service_history ON maintenance_records(car_id, starts_at);
CREATE INDEX unfinished_service ON maintenance_records(car_id, ends_at) WHERE completed_at IS NULL;
CREATE INDEX selected_extras ON rental_extras(extra_id);
CREATE INDEX receipts ON payments(rental_id, paid_at);
CREATE INDEX receipt_dates ON payments(paid_at);
CREATE INDEX receipt_authors ON payments(recorded_by);
CREATE INDEX active_roles ON users(role) WHERE is_active;
CREATE INDEX audit_actors ON admin_audit_log(actor_id, occurred_at);
CREATE INDEX audit_targets ON admin_audit_log(target_user_id, occurred_at);
CREATE INDEX audit_time ON admin_audit_log(occurred_at);
CREATE INDEX upgrade_authors ON schema_migrations(applied_by);

CREATE FUNCTION reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Protected history' USING ERRCODE = '23514';
END $$;
CREATE TRIGGER protect_audit BEFORE UPDATE OR DELETE OR TRUNCATE ON admin_audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION reject_change();
CREATE TRIGGER protect_ledger BEFORE UPDATE OR DELETE OR TRUNCATE ON schema_migrations
    FOR EACH STATEMENT EXECUTE FUNCTION reject_change();
CREATE TRIGGER protect_accounts BEFORE DELETE OR TRUNCATE ON users
    FOR EACH STATEMENT EXECUTE FUNCTION reject_change();
CREATE TRIGGER protect_receipts BEFORE UPDATE OR DELETE OR TRUNCATE ON payments
    FOR EACH STATEMENT EXECUTE FUNCTION reject_change();
CREATE TRIGGER protect_prices BEFORE UPDATE OR DELETE ON rental_extras
    FOR EACH ROW EXECUTE FUNCTION reject_change();
CREATE TRIGGER protect_rentals BEFORE DELETE ON rentals FOR EACH ROW EXECUTE FUNCTION reject_change();
CREATE TRIGGER protect_bookings BEFORE DELETE ON reservations
    FOR EACH ROW EXECUTE FUNCTION reject_change();
CREATE TRIGGER protect_service BEFORE DELETE ON maintenance_records
    FOR EACH ROW EXECUTE FUNCTION reject_change();

-- The car exists even when no scheduling rows do. Recheck in a separate statement.
CREATE FUNCTION check_window() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, rental, pg_temp AS $$
DECLARE
    location bigint;
BEGIN
    SELECT branch_id INTO location FROM cars WHERE id = NEW.car_id AND is_active FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Missing or inactive vehicle' USING ERRCODE = '23503';
    END IF;
    IF TG_TABLE_NAME = 'reservations' THEN
        IF NEW.branch_id <> location OR NEW.status <> 'confirmed' THEN
            RAISE EXCEPTION 'Invalid booking' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF EXISTS (SELECT FROM reservations WHERE car_id = NEW.car_id AND status = 'confirmed'
               AND starts_at < NEW.ends_at AND NEW.starts_at < ends_at)
       OR EXISTS (SELECT FROM rentals WHERE car_id = NEW.car_id AND returned_at IS NULL
               AND (due_at <= clock_timestamp()
                    OR (picked_up_at < NEW.ends_at AND NEW.starts_at < due_at)))
       OR EXISTS (SELECT FROM maintenance_records WHERE car_id = NEW.car_id AND completed_at IS NULL
               AND (ends_at <= clock_timestamp()
                    OR (starts_at < NEW.ends_at AND NEW.starts_at < ends_at))) THEN
        RAISE EXCEPTION 'Schedule conflict' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER booking_window BEFORE INSERT ON reservations
    FOR EACH ROW EXECUTE FUNCTION check_window();
CREATE TRIGGER maintenance_window BEFORE INSERT ON maintenance_records
    FOR EACH ROW EXECUTE FUNCTION check_window();

CREATE TRIGGER fixed_booking BEFORE UPDATE ON reservations FOR EACH ROW
    WHEN (OLD.status <> 'confirmed' OR (OLD.review_required AND NEW.status = 'converted')
          OR (NEW.id,NEW.car_id,NEW.branch_id,NEW.customer_id,NEW.starts_at,NEW.ends_at,NEW.created_at)
             IS DISTINCT FROM
             (OLD.id,OLD.car_id,OLD.branch_id,OLD.customer_id,OLD.starts_at,OLD.ends_at,OLD.created_at))
    EXECUTE FUNCTION reject_change();
CREATE TRIGGER fixed_maintenance BEFORE UPDATE ON maintenance_records FOR EACH ROW
    WHEN (OLD.completed_at IS NOT NULL OR
          (NEW.id,NEW.car_id,NEW.starts_at,NEW.ends_at) IS DISTINCT FROM
          (OLD.id,OLD.car_id,OLD.starts_at,OLD.ends_at))
    EXECUTE FUNCTION reject_change();
CREATE TRIGGER fixed_rental BEFORE UPDATE ON rentals FOR EACH ROW
    WHEN (OLD.returned_at IS NOT NULL OR
          (NEW.id,NEW.reservation_id,NEW.car_id,NEW.picked_up_at,NEW.due_at,NEW.pickup_km,NEW.daily_rate)
          IS DISTINCT FROM
          (OLD.id,OLD.reservation_id,OLD.car_id,OLD.picked_up_at,OLD.due_at,OLD.pickup_km,OLD.daily_rate))
    EXECUTE FUNCTION reject_change();
CREATE TRIGGER mileage_progress BEFORE UPDATE ON cars FOR EACH ROW
    WHEN (NEW.mileage_km < OLD.mileage_km) EXECUTE FUNCTION reject_change();

CREATE FUNCTION check_conversion() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, rental, pg_temp AS $$
DECLARE
    booking bigint;
BEGIN
    IF TG_TABLE_NAME = 'reservations' THEN
        booking := NEW.id;
    ELSE
        booking := NEW.reservation_id;
    END IF;
    IF EXISTS (
        SELECT FROM reservations b LEFT JOIN rentals r ON r.reservation_id = b.id
        WHERE b.id = booking AND ((b.status = 'converted') <> (r.id IS NOT NULL)
          OR r.picked_up_at < b.starts_at OR r.due_at <> b.ends_at)
    ) THEN
        RAISE EXCEPTION 'Inconsistent conversion' USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER booking_conversion AFTER INSERT OR UPDATE ON reservations
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_conversion();
CREATE CONSTRAINT TRIGGER rental_conversion AFTER INSERT ON rentals
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_conversion();

CREATE FUNCTION check_receipt() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, rental, pg_temp AS $$
DECLARE
    charge numeric;
BEGIN
    SELECT total_charge INTO charge FROM rentals WHERE id = NEW.rental_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Unknown rental' USING ERRCODE = '23503';
    END IF;
    IF charge IS NULL OR NEW.amount > charge -
        (SELECT coalesce(sum(amount),0) FROM payments WHERE rental_id = NEW.rental_id) THEN
        RAISE EXCEPTION 'Rental is open or payment exceeds balance' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER receipt_limit BEFORE INSERT ON payments
    FOR EACH ROW EXECUTE FUNCTION check_receipt();
