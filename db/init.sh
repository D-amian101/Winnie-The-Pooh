#!/bin/sh
# Runs once, when the database volume is first created.
set -eu
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /schema.sql
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -v cpw="$COLLECTOR_DB_PASSWORD" -v dpw="$DASHBOARD_DB_PASSWORD" -f /roles.sql
