#!/usr/bin/env bash
# Run from a trusted machine/runner with PostgreSQL client and age installed.
# Configure PGSERVICE/PGPASSFILE or PGHOST/PGPORT/PGUSER/PGDATABASE securely.
# The destination must exist in a private directory. No plaintext dump is written.
set -euo pipefail
umask 077

if [[ $# -ne 2 || -z "${PGSERVICE:-}${PGHOST:-}" ]]; then
    printf '%s\n' 'Usage: set PGSERVICE or PGHOST; backup_postgres.sh AGE_PUBLIC_RECIPIENT DESTINATION.dump.age' >&2
    exit 2
fi
recipient="$1"
destination="$2"
[[ "$recipient" == age1* && "$destination" == *.dump.age ]] || {
    printf '%s\n' 'Expected an age public recipient and .dump.age destination' >&2
    exit 2
}
command -v pg_dump >/dev/null && command -v age >/dev/null || {
    printf '%s\n' 'Install PostgreSQL client and age first' >&2
    exit 2
}
[[ ! -e "$destination" ]] || { printf '%s\n' 'Destination already exists' >&2; exit 2; }
export PGSSLMODE="${PGSSLMODE:-require}"
export PGCONNECT_TIMEOUT="${PGCONNECT_TIMEOUT:-15}"
tmp=$(mktemp "${destination}.partial.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
# pipefail and atomic link: no final file on failure and never overwrite.
if ! pg_dump --no-password --format=custom --no-owner --no-acl | age -r "$recipient" > "$tmp"; then
    printf '%s\n' 'Backup FAILED; incomplete encrypted output removed' >&2
    exit 1
fi
[[ -s "$tmp" ]] || { printf '%s\n' 'Backup FAILED: empty output' >&2; exit 1; }
ln -- "$tmp" "$destination"
printf '%s\n' 'Encrypted backup completed. Validate restoration in an isolated database.'
