CREATE ROLE collector LOGIN PASSWORD :'cpw';
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO collector;

CREATE ROLE dashboard LOGIN PASSWORD :'dpw';
GRANT SELECT ON ALL TABLES IN SCHEMA public TO dashboard;
ALTER ROLE dashboard SET default_transaction_read_only = on;
ALTER ROLE dashboard SET statement_timeout = '10s';
