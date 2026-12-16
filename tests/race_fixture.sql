-- Independent transactions must see committed bookings and immutable payments.
-- A fresh, randomly named namespace keeps every installed history guard intact.
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '5s';
SELECT set_config('rental.race_fixture', :'fixture', true);
DO $guard$
BEGIN
    IF current_database() <> 'car_rental_test' OR current_user <> 'car_rental_user'
       OR inet_server_addr() IS DISTINCT FROM inet '127.0.0.1'
       OR inet_server_port() IS DISTINCT FROM 5433
       OR current_setting('server_version_num')::int / 10000 <> 17
       OR current_setting('rental.race_fixture') !~ '^race_[0-9a-f]{32}$' THEN
        RAISE EXCEPTION 'Unexpected test target';
    END IF;
END
$guard$;

\if :cleanup
    DROP SCHEMA :"fixture" CASCADE;
\else
    CREATE SCHEMA :"fixture";
    SET LOCAL search_path = :"fixture", pg_catalog;
    \ir ../sql/tables.sql
    \ir ../sql/integrity.sql
    \ir ../sql/reports.sql
    ALTER FUNCTION check_window() SET search_path = pg_catalog, :"fixture", pg_temp;
    ALTER FUNCTION check_conversion() SET search_path = pg_catalog, :"fixture", pg_temp;
    ALTER FUNCTION check_receipt() SET search_path = pg_catalog, :"fixture", pg_temp;
\endif
