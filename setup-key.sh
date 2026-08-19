#!/usr/bin/env bash
# Mint a Homebox API key for the homebox-add skill and write it to ~/.claude/homebox.key.
# Prompts for credentials; nothing is echoed, logged, or passed on the command line.
# Re-run this when the key expires (the skill reports a 401).
set -euo pipefail

# Instance root, without /api/v1, read out of homebox.py. Parsed rather than
# imported: homebox.py reads the key file at import time, and that file is what
# this script exists to create.
PLACEHOLDER="http://192.168.1.100:3100"
BASE=$(sed -n 's/^BASE[[:space:]]*=[[:space:]]*"\(.*\)".*/\1/p' \
       "$(dirname "$0")/homebox.py" | head -1)
BASE="${BASE%/}"; BASE="${BASE%/api/v1}"
if [[ -z "$BASE" || "$BASE" == "$PLACEHOLDER" ]]; then
  read -rp "Homebox base URL (e.g. https://homebox.example.com): " BASE
fi
BASE="${BASE%/}"; BASE="${BASE%/api/v1}"

KEYFILE="$HOME/.claude/homebox.key"
KEYNAME="${HOMEBOX_KEY_NAME:-claude-code}"

read -rp  "Homebox username (email): " HB_USER
read -rsp "Homebox password: " HB_PASS; echo

# Login. Credentials go through the environment, not argv, so they stay out of ps.
TOKEN=$(HB_USER="$HB_USER" HB_PASS="$HB_PASS" BASE="$BASE" python3 -c '
import json, os, urllib.request
body = json.dumps({"username": os.environ["HB_USER"],
                   "password": os.environ["HB_PASS"],
                   "stayLoggedIn": False}).encode()
req = urllib.request.Request(os.environ["BASE"] + "/api/v1/users/login", data=body,
                             headers={"Content-Type": "application/json"})
print(json.load(urllib.request.urlopen(req))["token"])
' 2>/dev/null) || { echo "Login failed - check username/password." >&2; exit 1; }
unset HB_PASS

# Homebox has returned the token both bare and "Bearer "-prefixed across versions.
AUTH="$TOKEN"
[[ "$AUTH" == Bearer* ]] || AUTH="Bearer $TOKEN"

# Computed in python: `date -d` is GNU-only and fails on macOS and BSD.
EXPIRES=$(python3 -c 'import datetime as dt
print((dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3650)).strftime("%Y-%m-%dT%H:%M:%SZ"))')

umask 077
mkdir -p "$(dirname "$KEYFILE")"
curl -fsS -X POST "$BASE/api/v1/users/self/api-keys" \
     -H "Authorization: $AUTH" -H "Content-Type: application/json" \
     -d "{\"name\":\"$KEYNAME\",\"expiresAt\":\"$EXPIRES\"}" \
  | python3 -c 'import json,sys; sys.stdout.write(json.load(sys.stdin)["token"])' > "$KEYFILE"
chmod 600 "$KEYFILE"

[[ -s "$KEYFILE" ]] || { echo "No token written - check the response above." >&2; exit 1; }

STATUS=$(curl -s -o /dev/null -w '%{http_code}' \
  -H "Authorization: Bearer $(cat "$KEYFILE")" "$BASE/api/v1/entities")
if [[ "$STATUS" == "200" ]]; then
  echo "OK - key written to $KEYFILE (mode 600, expires $EXPIRES) and verified against /entities."
else
  echo "Key written but /entities returned HTTP $STATUS - not usable yet." >&2
  exit 1
fi
