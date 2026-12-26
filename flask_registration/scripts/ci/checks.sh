# Shared by uptime_check.sh and health_check.sh (sourced, not run).
#
# MAIN_URL      the main site, default https://globalunionforum.org
# TICK_SECRET   the secret of the tick (for GET /intern/domeinen)
# ATTEMPTS      attempts per address, default 4
# PAUSE         seconds between attempts, default 30
# MAX_TIME      seconds per attempt, default 30
# LOCAL_ADDR    only for a test: send every domain to this host:port over
#               http, with the domain in the Host header

MAIN_URL="${MAIN_URL:-https://globalunionforum.org}"
MAIN_URL="${MAIN_URL%/}"
ATTEMPTS="${ATTEMPTS:-4}"
PAUSE="${PAUSE:-30}"
MAX_TIME="${MAX_TIME:-30}"
MAIN_DOMAIN=$(printf '%s' "$MAIN_URL" | sed -E 's#^https?://([^/]+).*#\1#')

# curl_domain <domain> <path> [curl options...]: one request to a domain.
curl_domain() {
  local domain="$1" path="$2"
  shift 2
  if [ -n "${LOCAL_ADDR:-}" ]; then
    curl --silent --show-error --max-time "$MAX_TIME" -H "Host: $domain" -H 'X-Forwarded-Proto: https' \
      --user-agent 'Open Democracy Platform check' "$@" "http://$LOCAL_ADDR$path"
  else
    curl --silent --show-error --max-time "$MAX_TIME" --user-agent 'Open Democracy Platform check' \
      "$@" "https://$domain$path"
  fi
}

# check <domain> <path>: 200 within ATTEMPTS attempts, else an error.
check() {
  local domain="$1" path="$2" attempt code
  for attempt in $(seq "$ATTEMPTS"); do
    code=$(curl_domain "$domain" "$path" --output /dev/null --write-out '%{http_code}' || true)
    if [ "$code" = "200" ]; then
      echo "OK: $domain$path (attempt $attempt)"
      return 0
    fi
    echo "Attempt $attempt: $domain$path answered ${code:-nothing}"
    [ "$attempt" -lt "$ATTEMPTS" ] && sleep "$PAUSE"
  done
  echo "::error::$domain$path did not answer 200 after $ATTEMPTS attempts"
  return 1
}

# domains: the primary domains of the brands that are on, from GET
# /intern/domeinen on the main domain (from the memory of the app, no
# database). Prints one per line. Exit 2 on 404: an app from before
# 27 December 2026 without the path, which happens once, while the new
# workflow runs before Render has deployed the new app (a red scheduled run
# on the newest commit would stop that deploy). Exit 1 on anything else.
domains() {
  local answer code body
  if [ -z "${TICK_SECRET:-}" ]; then
    echo "::error::The GitHub secret TICK_SECRET is missing" >&2
    return 1
  fi
  answer=$(curl_domain "$MAIN_DOMAIN" /intern/domeinen -H "Authorization: Bearer $TICK_SECRET" \
             --write-out '\n%{http_code}' || printf '\n000')
  code=$(printf '%s' "$answer" | tail -n1)
  body=$(printf '%s' "$answer" | sed '$d')
  if [ "$code" = "404" ]; then
    echo "::warning::$MAIN_DOMAIN/intern/domeinen answered 404: an app from before this check" >&2
    return 2
  fi
  if [ "$code" != "200" ]; then
    echo "::error::$MAIN_DOMAIN/intern/domeinen answered $code" >&2
    return 1
  fi
  for broken in $(printf '%s' "$body" | jq -r '.brands[] | select(.broken) | .slug'); do
    echo "::warning::Brand $broken failed at the start" >&2
  done
  printf '%s' "$body" | jq -r '.brands[].domain'
}
