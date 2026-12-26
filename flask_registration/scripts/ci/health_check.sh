#!/usr/bin/env bash
# The check with the databases: the last step of the hourly tick
# (.github/workflows/tik.yml), in the same run, so each database wakes once
# an hour for the tick and this check together. GET /health/all on the main
# domain (the database of every brand that is on), and GET /health on the
# domain of every other brand (its domain, DNS and certificate, and its
# database).
#
# All checks run at the same time, each with ATTEMPTS attempts and a pause
# (a database that is waking up gives no false alarm), so the step takes as
# long with ten brands as with one. Red when the list of brands cannot be
# had (the main domain is still checked) or a check keeps failing.
# Settings: scripts/ci/checks.sh.
set -u
. "$(dirname "$0")/checks.sh"

failed=0
LIST=$(domains)
case $? in
  0) ;;
  2) # An app from before the list: the domains from /health/all, as before.
     LIST=$(curl_domain "$MAIN_DOMAIN" /health/all | jq -r '.brands[]?.domain' 2>/dev/null) ;;
  *) LIST=""; failed=1 ;;
esac
pids=""
check "$MAIN_DOMAIN" /health/all &
pids="$pids $!"
for domain in $LIST; do
  [ "$domain" = "$MAIN_DOMAIN" ] && continue
  check "$domain" /health &
  pids="$pids $!"
done
for pid in $pids; do
  wait "$pid" || failed=1
done
exit "$failed"
