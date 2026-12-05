#!/usr/bin/env bash
# Run on the Compose host. Destination should be on a restricted, encrypted backup mount.
set -euo pipefail
umask 077
target=${1:?Usage: ops/backup.sh /absolute/backup/directory}
[[ "$target" = /* ]] || { echo 'Supply an absolute backup directory.' >&2; exit 2; }
mkdir -p "$target"
cd "$(dirname "$0")/.."
local_tmp=$(mktemp -d "$target/.impirex.XXXXXXXX")
remote_tmp=$(docker compose exec -T studio mktemp -d /tmp/impirex-backup.XXXXXXXX)
cleanup() {
  rm -f "$local_tmp/snapshot.db"
  rmdir "$local_tmp" || true
  docker compose exec -T studio rm -f "$remote_tmp/snapshot.db" >/dev/null || true
  docker compose exec -T studio rmdir "$remote_tmp" >/dev/null || true
}
trap cleanup EXIT
docker compose exec -T studio python manage.py backup "$remote_tmp/snapshot.db"
docker compose cp "studio:$remote_tmp/snapshot.db" "$local_tmp/snapshot.db"
chmod 600 "$local_tmp/snapshot.db"
name="$target/impirex-$(date -u +%Y%m%dT%H%M%SZ)-${local_tmp##*.}.db"
ln "$local_tmp/snapshot.db" "$name"
printf '%s\n' "$name"
