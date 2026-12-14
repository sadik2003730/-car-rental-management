CREATE VIEW monthly_revenue AS
SELECT date_trunc('month', paid_at AT TIME ZONE 'Europe/Istanbul')::date AS payment_month,
       sum(amount) AS revenue
FROM payments GROUP BY 1;

CREATE VIEW popular_models AS
SELECT m.id AS model_id, m.make, m.model_name, m.model_year, count(*) AS pickup_count
FROM rentals r JOIN cars c ON c.id = r.car_id JOIN car_models m ON m.id = c.model_id
GROUP BY m.id;

CREATE VIEW overdue_rentals AS
SELECT r.id AS rental_id, r.car_id, b.customer_id, b.branch_id, r.picked_up_at, r.due_at
FROM rentals r JOIN reservations b ON b.id = r.reservation_id
WHERE r.returned_at IS NULL AND r.due_at <= now();

CREATE VIEW rental_balances AS
SELECT r.id AS rental_id, r.total_charge, coalesce(p.paid, 0) AS paid,
       r.total_charge - coalesce(p.paid, 0) AS balance
FROM rentals r LEFT JOIN (
    SELECT rental_id, sum(amount) AS paid FROM payments GROUP BY rental_id
) p ON p.rental_id = r.id
WHERE r.returned_at IS NOT NULL;

CREATE VIEW branch_activity AS
SELECT b.branch_id, date_trunc('month', r.picked_up_at AT TIME ZONE 'Europe/Istanbul')::date
       AS pickup_month, count(*) AS pickup_count
FROM rentals r JOIN reservations b ON b.id = r.reservation_id
GROUP BY 1, 2;
