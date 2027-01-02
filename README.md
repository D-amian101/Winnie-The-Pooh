# Honeypot

A public SSH and Telnet honeypot that can't be used to attack anyone else, with a private dashboard to watch it.

- **Sensor:** [Cowrie](https://github.com/cowrie/cowrie) on a disposable server in its own AWS account. The cloud firewall blocks every new outbound connection.
- **Collector:** connects to the sensor once a minute, copies new log lines, and checks every field.
- **Attack map:** countries are looked up in a file on your own server, so attacker addresses are never sent anywhere. Refresh it weekly with `collector/update-geo.sh`.
- **Dashboard:** read-only, and reachable only over WireGuard.

## Status

| Part | State |
| --- | --- |
| Collector, API and dashboard page | Written, with tests |
| Cowrie settings | Written, and tried with Cowrie 3.1.14 |
| Docker setup | Written, and run end to end on one computer with stand-ins for AWS |
| AWS setup ([`infra/`](infra/README.md)) | Written and tested without AWS. Not yet used on a real account |
| Reading AWS flow logs | Written, with tests. Not yet tried with real flow logs |
| Phone alerts | Written, and tried with ntfy 2.41.0 |

Until `FLOW_LOGS` is set in `.env`, the dashboard says "Not confirmed" instead of "Contained". That is intended.

**Don't open the sensor to the internet until [every go-live check](runbooks/go-live.md) passes.**

## Try it on your computer

You need Python 3.12 or later, Node 24 and PostgreSQL.

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://postgres:PASSWORD@127.0.0.1/postgres .venv/bin/pytest -q
cd dashboard/web && npm ci && npm run build
```

To open the dashboard, load `db/schema.sql` and `db/roles.sql` into a database (`psql -v cpw=PASSWORD -v dpw=PASSWORD`), then run this from `dashboard/api`:

```sh
DATABASE_URL=postgresql://dashboard:PASSWORD@127.0.0.1/honeypot WEB_DIR=../web/dist ../../.venv/bin/uvicorn main:app
```

The tests create and drop a database called `honeypot_test`, and the `collector` and `dashboard` roles. Don't point them at a real one.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately, as [SECURITY.md](SECURITY.md) explains. Data and code from others are listed in [THIRD_PARTY.md](THIRD_PARTY.md).

## Never commit

Real logs, captured files, server addresses, keys, `.env` or OpenTofu state. Tests use made-up events and addresses reserved for documentation.

## License

[MIT](LICENSE). Data and code from others keep their own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).
