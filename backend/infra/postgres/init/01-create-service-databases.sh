#!/bin/bash
# Runs once, when the Postgres volume is first created.
# One database and one login role per service. A service's role can open only its own database.
# KOSH_DB_PASSWORD is a development password. Production uses separate, managed secrets.
set -euo pipefail

SERVICES="auth audit pii document profile retrieval calc market agent monitoring"

for svc in $SERVICES; do
  role="${svc}_svc"
  db="${svc}_db"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
CREATE ROLE ${role} LOGIN PASSWORD '${KOSH_DB_PASSWORD}';
CREATE DATABASE ${db} OWNER ${role};
REVOKE CONNECT ON DATABASE ${db} FROM PUBLIC;
GRANT CONNECT ON DATABASE ${db} TO ${role};
SQL
done

# pgvector is needed by retrieval-service only.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname retrieval_db -c "CREATE EXTENSION IF NOT EXISTS vector;"
