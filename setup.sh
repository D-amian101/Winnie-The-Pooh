#!/bin/bash
# Run once on the monitoring server. Makes passwords, the collector's key and .env.
set -euo pipefail
cd "$(dirname "$0")"
[ ! -e .env ] || { echo ".env already exists, so there is nothing to do. Edit it by hand." >&2; exit 1; }
random() { openssl rand -hex 24; }

user=${DASHBOARD_USER:-}
[ -n "$user" ] || read -rp "Choose a user name for the dashboard: " user
[[ $user =~ ^[A-Za-z0-9_-]+$ ]] || { echo "Use letters, digits, - and _ only." >&2; exit 1; }
password=$(openssl rand -base64 18)
caddy=$(sed -n 's/^ *image: \(caddy@.*\)/\1/p' compose.yaml)
hash=$(printf '%s' "$password" | docker run --rm -i --network none "$caddy" caddy hash-password)
topic=honeypot-$(openssl rand -hex 12)

mkdir -p secrets geo
[ -e secrets/sensor_key ] || ssh-keygen -q -t ed25519 -N "" -C collector -f secrets/sensor_key
touch secrets/known_hosts
# The collector runs as user 10001 and must be the only one who can read its key.
docker run --rm --network none -v "$PWD/secrets:/s" --entrypoint sh "$caddy" -c 'chown 10001:10001 /s/sensor_key && chmod 400 /s/sensor_key && chmod 644 /s/known_hosts'

umask 077
sed -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(random)|" \
    -e "s|^COLLECTOR_DB_PASSWORD=.*|COLLECTOR_DB_PASSWORD=$(random)|" \
    -e "s|^DASHBOARD_DB_PASSWORD=.*|DASHBOARD_DB_PASSWORD=$(random)|" \
    -e "s|^DASHBOARD_USER=.*|DASHBOARD_USER=$user|" \
    -e "s|^DASHBOARD_PASSWORD_HASH=.*|DASHBOARD_PASSWORD_HASH='$hash'|" \
    -e "s|^NTFY_TOPIC=.*|NTFY_TOPIC=$topic|" .env.example > .env
umask 022
./collector/update-geo.sh || echo "No country data yet. Run collector/update-geo.sh later." >&2

cat <<DONE

Save these in your password manager. The password is not shown again.
  Dashboard user:      $user
  Dashboard password:  $password
  Phone alert topic:   $topic   (subscribe to it in the ntfy app)

For infra/image/terraform.tfvars on your own computer:
  collector_public_key = "$(cat secrets/sensor_key.pub)"

Still to fill in, in .env: SENSOR_HOST and FLOW_LOGS.
DONE
