#!/usr/bin/env bash
# Run from the project root: pg_virtualenv -t bash tests/stock_constraints_postgres.sh
set -eu
: "${PG_CLUSTER_CONF_ROOT:?Run under pg_virtualenv}"
# Always create a fresh database. Existing databases must never be reused.
export DB_NAME="stock_constraints_$$"
export DB_HOST="${PGHOST:?}" DB_PORT="${PGPORT:?}" DB_USER="${PGUSER:?}" DB_PASS="${PGPASSWORD:?}"
export DATABASE_URL="postgresql:///${DB_NAME}" PYTHONPATH=. PYTHON_DOTENV_DISABLED=1
createdb "$DB_NAME"
export PGDATABASE="$DB_NAME"

migrate() { venv/bin/python -m alembic "$@"; }
sql() { psql -XqAt -v ON_ERROR_STOP=1 "$@"; }

migrate upgrade ccad41b63c9c
sql <<'SQL'
INSERT INTO inventory (id,name,price,stock) VALUES (20,'test',1,-1);
INSERT INTO stock_logs (id,log_type,change_amount) VALUES (30,'IN',NULL),(31,'OUT',0);
SQL
if report=$(migrate upgrade 7b3e1f6c9a42 2>&1); then exit 1; fi
[[ "$report" == *'inventory.stock: 1 NULL/negative rows, sample IDs [20]'* ]]
[[ "$report" == *'stock_logs.change_amount: 2 nonpositive/NULL IN/OUT rows, sample IDs [30, 31]'* ]]
[[ $(sql -c 'SELECT version_num FROM alembic_version') == ccad41b63c9c ]]
[[ $(sql -c 'SELECT stock FROM inventory WHERE id=20') == -1 ]]
[[ $(sql -c 'SELECT count(*) FROM stock_logs WHERE change_amount IS NULL OR change_amount=0') == 2 ]]

sql <<'SQL'
UPDATE inventory SET stock=0;
UPDATE stock_logs SET change_amount=1;
SQL
migrate upgrade 7b3e1f6c9a42
sql <<'SQL'
INSERT INTO inventory (name,price,stock) VALUES ('zero',1,0);
INSERT INTO transactions (transaction_type,quantity) VALUES ('IN',0),('OUT',0),('UPDATE',0);
INSERT INTO stock_logs (log_type,change_amount) VALUES ('UPDATE',0),('UPDATE',NULL),('IN',1),('OUT',1);
DO $$
DECLARE
    kind logtype;
    amount integer;
BEGIN
    BEGIN
        UPDATE inventory SET stock=-1;
        RAISE EXCEPTION 'accepted negative stock';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        UPDATE inventory SET stock=NULL;
        RAISE EXCEPTION 'accepted NULL stock';
    EXCEPTION WHEN not_null_violation THEN NULL;
    END;
    FOREACH kind IN ARRAY ARRAY['IN','OUT']::logtype[] LOOP
        FOREACH amount IN ARRAY ARRAY[-1,0,NULL]::integer[] LOOP
            BEGIN
                INSERT INTO stock_logs (log_type,change_amount) VALUES (kind,amount);
                RAISE EXCEPTION 'accepted % amount %',kind,amount;
            EXCEPTION WHEN check_violation THEN NULL;
            END;
        END LOOP;
    END LOOP;
END $$;
SQL
migrate downgrade ccad41b63c9c
sql <<'SQL'
UPDATE inventory SET stock=-1;
INSERT INTO stock_logs (log_type,change_amount) VALUES ('OUT',0),('IN',NULL);
SQL
