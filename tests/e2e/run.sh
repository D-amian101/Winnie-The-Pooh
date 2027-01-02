#!/bin/bash
# Run the real Docker setup on this computer, with stand-ins for AWS and the phone.
# Needs Docker, curl, jq, ssh-keygen and Python with paramiko. Takes about 2 minutes.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
E2E_DIR=$(mktemp -d); export E2E_DIR
PYTHON=${PYTHON:-python3}
say() { echo; echo "== $*"; }
fail() { echo "FAILED: $*" >&2; exit 1; }
try() { # seconds, command...: wait until the command works
  local end=$((SECONDS + $1)); shift
  until "$@" > /dev/null 2>&1; do [ $SECONDS -lt $end ] || return 1; sleep 2; done
}

# A copy, so your own .env and secrets are never touched.
git ls-files -z --cached --others --exclude-standard | tar --null -T - -c | tar -x -C "$E2E_DIR" --one-top-level=repo
cd "$E2E_DIR/repo"
mkdir -p "$E2E_DIR/var/log/cowrie" "$E2E_DIR/var/lib/cowrie/downloads" "$E2E_DIR/var/lib/cowrie/tty" "$E2E_DIR/keys" sensor/local secrets geo
monitor() { docker compose -p hp-e2e -f compose.yaml -f tests/e2e/compose.yaml ${E2E_EXTRA:+-f "$E2E_EXTRA"} "$@"; }
sensor() { docker compose -p hp-e2e-sensor -f sensor/compose.yaml -f "$E2E_DIR/ports.yaml" "$@"; }
done_() {
  code=$?
  if [ $code != 0 ]; then monitor ps -a; monitor logs --tail 25; sensor logs --tail 25; fi
  monitor down -v -t 2 > /dev/null 2>&1; sensor down -t 2 > /dev/null 2>&1
  docker run --rm -v "$E2E_DIR:/d" --entrypoint sh "$caddy" -c 'rm -rf /d/*'; rmdir "$E2E_DIR"
  exit $code
}
caddy=$(sed -n 's/^ *image: \(caddy@.*\)/\1/p' compose.yaml)
trap done_ EXIT

say "Settings"
ssh-keygen -q -t ed25519 -N "" -f "$E2E_DIR/keys/host"
DASHBOARD_USER=tester ./setup.sh > "$E2E_DIR/setup.txt"
password=$(sed -n 's/^ *Dashboard password: *//p' "$E2E_DIR/setup.txt")
topic=$(sed -n 's/^NTFY_TOPIC=//p' .env)
echo "restrict $(cat secrets/sensor_key.pub)" > "$E2E_DIR/keys/logreader_keys"
echo "[sensor]:52022 $(cut -d' ' -f1,2 "$E2E_DIR/keys/host.pub")" | docker run --rm -i -v "$PWD/secrets:/s" --entrypoint sh "$caddy" -c 'cat > /s/known_hosts'
prefix=AWSLogs/123456789012/vpcflowlogs/us-east-1
sed -i -e 's|^SENSOR_HOST=.*|SENSOR_HOST=sensor|' -e "s|^FLOW_LOGS=.*|FLOW_LOGS=s3://flow-logs/$prefix/|" \
  -e 's|^WIREGUARD_IP=.*|WIREGUARD_IP=127.0.0.1|' -e 's|^NTFY_URL=.*|NTFY_URL=http://phone|' .env

say "Cowrie, with its real limits"
sed 's/^hostname = .*/hostname = web-07/' sensor/cowrie.cfg > sensor/local/cowrie.cfg
cp sensor/userdb.txt sensor/local/
cat > "$E2E_DIR/ports.yaml" <<Y
services:
  cowrie:
    ports: !override ["127.0.0.1:12222:2222", "127.0.0.1:12223:2223"]
    volumes: ["$E2E_DIR/var:/cowrie/cowrie-git/var"]
Y
sed -i '\|/srv/cowrie/var:|d' sensor/compose.yaml
docker run --rm -v "$E2E_DIR/var:/v" --entrypoint chown "$caddy" -R 999:999 /v
sensor up -d
# shellcheck disable=SC2016  # the inner bash fills in $x
try 60 bash -c 'exec 3<>/dev/tcp/127.0.0.1/12222; read -t 3 -ru 3 x; [[ $x == SSH-* ]]' || fail "Cowrie did not start"
"$PYTHON" "$root/tests/e2e/visitor.py" 127.0.0.1 12222

say "Monitoring side"
monitor up -d --build
dash() { curl -sSf --max-time 10 --cacert "$E2E_DIR/ca.crt" -u "tester:$password" "https://127.0.0.1$1"; }
try 60 monitor cp caddy:/data/caddy/pki/authorities/local/root.crt "$E2E_DIR/ca.crt" || fail "Caddy made no certificate"
ready() { dash "/api/overview" | jq -e "$1"; }
try 90 ready '.totals.connections >= 3' || { dash /api/overview || true; fail "visits never reached the dashboard"; }
[ "$(curl -s -o /dev/null -w '%{http_code}' --cacert "$E2E_DIR/ca.crt" https://127.0.0.1/)" = 401 ] || fail "the dashboard opened without a password"
[[ $(dash /) == *"<script"* ]] || fail "the page is missing"
ready '.totals.files == 1 and .health.pull_ok and .health.status == "unknown"' > /dev/null || fail "wrong totals"
ready '[.logins[].name] | index("<b>test</b> / no") != null' > /dev/null || fail "the login with HTML is missing"

say "Outgoing-traffic check"
flow_file() { # name, action
  local now; now=$(date +%s)
  printf '%s\n' "start end srcaddr dstaddr srcport dstport protocol tcp-flags action flow-direction log-status" \
    "$((now - 60)) $now 10.20.0.5 192.0.2.7 22 50111 6 18 ACCEPT egress OK" \
    "$((now - 60)) $now 10.20.0.5 192.0.2.7 41000 443 6 2 $2 egress OK" |
    monitor exec -T flowlogs python -c "
import boto3, datetime, gzip, sys
s3 = boto3.client('s3')
s3.create_bucket(Bucket='flow-logs')
day = datetime.datetime.now(datetime.timezone.utc).strftime('%Y/%m/%d')
s3.put_object(Bucket='flow-logs', Key=f'$prefix/{day}/$1.log.gz', Body=gzip.compress(sys.stdin.buffer.read()))"
}
phone() { monitor exec -T phone wget -qO- "http://127.0.0.1/$topic/json?poll=1"; }
told() { phone | jq -se "map(.title) | index(\"$1\") != null"; }
flow_file blocked REJECT
try 90 ready '.health.status == "contained" and .health.outbound_blocked_24h == 1' || fail "a blocked attempt did not show as contained"
told "Phone alerts are on" > /dev/null || fail "the phone got no first message"
flow_file escaped ACCEPT
try 90 ready '.health.status == "breach"' || fail "escaped traffic was not noticed"
try 90 told "Outbound traffic left the sensor" || fail "escaped traffic did not reach the phone"
phone | jq -r '"\(.priority) \(.title)"'

say "Locked doors"
way_out() { monitor exec -T "$1" cat /proc/net/route | awk '$2 == "00000000" { found = 1 } END { exit !found }'; }
way_out collector || fail "the collector has no way out"
if way_out api; then fail "the dashboard can reach the internet"; fi
ran=$(monitor exec -T collector ssh -F none -p 52022 -i /run/secrets/sensor_key -o BatchMode=yes \
  -o UserKnownHostsFile=/run/secrets/sensor_known_hosts logreader@sensor id 2>&1 || true)
[[ $ran != *uid=* && $ran == *"bad request"* ]] || fail "the collector's key can run other commands: $ran"

say "All checks passed"
