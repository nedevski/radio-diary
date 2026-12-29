#!/bin/sh
# Starts as root, gives the data folder to PUID:PGID, then runs the app as that user.
set -e

# Already another user, such as with "user:" in docker-compose.yml: nothing to prepare.
[ "$(id -u)" = 0 ] || exec "$@"

owner="${PUID:-99}:${PGID:-100}"
# Only the folder and the app's own files, in case DATA_PATH points to a folder with other things in it.
# If this fails, the app may still work. Otherwise it explains what is wrong.
chown "$owner" /data 2>/dev/null || echo "Cannot change the owner of /data to $owner" >&2
for path in /data/radio.db /data/radio.db-journal /data/session.secret /data/backups; do
  [ -e "$path" ] || continue
  chown -Rh "$owner" "$path" 2>/dev/null || echo "Cannot change the owner of $path to $owner" >&2
done

exec setpriv --reuid "${PUID:-99}" --regid "${PGID:-100}" --clear-groups "$@"
