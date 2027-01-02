#!/bin/bash
# Show what a server said while it started. Use: infra/report.sh sensor   (or monitor)
# This comes from AWS's console log, not from the server's network connection.
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
  sensor) word=SENSOR ;;
  monitor) word=MONITOR ;;
  *) echo "Use: $0 sensor|monitor" >&2; exit 1 ;;
esac
id=$(tofu -chdir="$1" output -raw instance_id)
AWS_REGION=$(tofu -chdir="$1" output -raw region); AWS_PROFILE=$(tofu -chdir="$1" output -raw aws_profile)
export AWS_REGION AWS_PROFILE
lines=$(aws ec2 get-console-output --latest --instance-id "$id" --query Output --output text | tr -d '\r' | grep -o "$word: .*" || true)
[ -n "$lines" ] || { echo "Nothing yet. Wait two minutes and try again."; exit 1; }
echo "$lines"
key=$(echo "$lines" | sed -n 's/^SENSOR: HOST KEY //p' | tail -1)
if [ -n "$key" ]; then
  echo
  echo "On the monitoring server, put this one line in secrets/known_hosts:"
  echo "[$(tofu -chdir=sensor output -raw sensor_host)]:52022 $key"
fi
