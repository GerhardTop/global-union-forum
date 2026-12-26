#!/usr/bin/env bash
# The uptime check (.github/workflows/uptime.yml, every 15 minutes): does the
# app run, and are the domain, DNS and certificate of every brand right?
# Only GET /livez (answered before the database) and GET /intern/domeinen
# (from memory): not one database query, so Neon lets every database sleep.
# The databases are checked once an hour, after the tick (health_check.sh).
#
# The main domain is always checked, also when the list of brands cannot be
# had; then the run goes red. Settings: scripts/ci/checks.sh.
set -u
. "$(dirname "$0")/checks.sh"

failed=0
check "$MAIN_DOMAIN" /livez || failed=1
LIST=$(domains)
case $? in
  0) ;;
  2) exit "$failed" ;;   # an app from before the list: the main domain only
  *) exit 1 ;;
esac
for domain in $LIST; do
  [ "$domain" = "$MAIN_DOMAIN" ] && continue
  check "$domain" /livez || failed=1
done
exit "$failed"
