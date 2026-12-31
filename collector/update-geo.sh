#!/bin/sh
# Download the open IP-to-country file (sapics/ip-location-db, server-country, PDDL).
# Run weekly on the monitoring server. Lookups then happen locally, so no outside
# service ever learns which addresses you are watching.
set -eu
dir=${1:-geo}
base=https://github.com/sapics/ip-location-db/releases/download
file=server-country.mmdb
mkdir -p "$dir"
tmp=$(mktemp "$dir/.new.XXXXXX")
trap 'rm -f "$tmp"' EXIT
curl -fsSL --retry 3 -o "$tmp" "$base/latest/$file"
want=$(curl -fsSL --retry 3 "$base/checksum/$file.sha256" | cut -c1-64)
got=$(sha256sum "$tmp" | cut -c1-64)
[ "$want" = "$got" ] || { echo "checksum does not match, keeping the old file" >&2; exit 1; }
chmod 644 "$tmp"
mv "$tmp" "$dir/$file"
echo "updated $dir/$file"
