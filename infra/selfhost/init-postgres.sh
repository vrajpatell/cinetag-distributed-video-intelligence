#!/bin/sh
# Run by the official PostgreSQL image on an empty data volume.
set -eu
export CINETAG_DB_PASSWORD="$(cat /run/secrets/database_password)"
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 <<'SQL'
\getenv app_password CINETAG_DB_PASSWORD
CREATE ROLE cinetag LOGIN PASSWORD :'app_password';
CREATE EXTENSION IF NOT EXISTS vector;
ALTER DATABASE cinetag OWNER TO cinetag;
SQL
