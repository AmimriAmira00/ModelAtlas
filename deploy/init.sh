#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username postgres --dbname atlas <<'SQL'
\getenv pwd ATLAS_DB_PASSWORD
CREATE ROLE atlas LOGIN PASSWORD :'pwd' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE EXTENSION IF NOT EXISTS vector;
GRANT USAGE, CREATE ON SCHEMA public TO atlas;
SQL
