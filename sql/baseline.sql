-- Run through scripts.setup_db with psql 17 in one transaction.
\set ON_ERROR_STOP on
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '5s';
SELECT set_config('rental.expected', :'expected', true);
DO $guard$
BEGIN
    IF current_database() <> current_setting('rental.expected')
       OR current_database() NOT IN ('car_rental_dev', 'car_rental_test')
       OR current_user <> 'car_rental_user'
       OR inet_server_addr() IS DISTINCT FROM inet '127.0.0.1'
       OR inet_server_port() IS DISTINCT FROM 5433
       OR current_setting('server_version_num')::int / 10000 <> 17 THEN
        RAISE EXCEPTION 'Unexpected PostgreSQL target';
    END IF;
    PERFORM pg_advisory_xact_lock(454, 1);
END
$guard$;

-- Never reuse or replace an existing namespace.
CREATE SCHEMA rental;
REVOKE ALL ON SCHEMA rental FROM PUBLIC;
SET LOCAL search_path = rental, pg_catalog;
\ir tables.sql
\ir integrity.sql
\ir reports.sql

INSERT INTO schema_migrations(version, name) VALUES (1, 'baseline');
INSERT INTO admin_audit_log(action, outcome, schema_version) VALUES ('setup', 'success', 1);
