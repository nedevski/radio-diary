#!/bin/sh
# Starts as root, gives the data folder to user 99 and group 100, then runs the app as them.
# On Unraid these are nobody:users. Other systems do not need to have them.
set -e

# Already another user, such as with "user:" in docker-compose.yml: nothing to prepare.
[ "$(id -u)" = 0 ] || exec "$@"

owner=99:100
# Only the folder and the app's own files, in case DATA_PATH points to a folder with other things in it.
# If this fails, the app may still work. Otherwise it explains what is wrong.
chown "$owner" /data 2>/dev/null || echo "Cannot change the owner of /data to $owner" >&2
for path in /data/radio.db /data/radio.db-journal /data/session.secret /data/backups; do
  [ -e "$path" ] || continue
  chown -Rh "$owner" "$path" 2>/dev/null || echo "Cannot change the owner of $path to $owner" >&2
done

exec setpriv --reuid 99 --regid 100 --clear-groups "$@"
