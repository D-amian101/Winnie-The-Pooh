<div align="center">

<h1><img src="docs/banner.svg" width="100%" alt="Winnie The Pooh: a trap for internet attackers, and a private dashboard to watch what they try"></h1>

[![Checks](https://github.com/D-amian101/Winnie-The-Pooh/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/D-amian101/Winnie-The-Pooh/actions/workflows/checks.yml)

[How it works](#how-it-works) · [Status](#status) · [Try it](#try-it-on-your-computer) · [Contribute](#contributing)

<picture>
<source media="(prefers-reduced-motion: reduce)" srcset="docs/dashboard.png">
<img src="docs/demo.gif" width="850" alt="The dashboard in use: connections fly across a honeycomb world map to the sensor, then one session is opened to show the commands that were typed">
</picture>

<sub>The dashboard in action, filled with made-up attacks.</sub>

<br>

</div>

A **honeypot** is a fake server left open on purpose. Real users have no reason to connect, so almost everything that does is a scanner or an attacker. This one pretends to offer SSH and Telnet, two common ways to log in to a server, and records the passwords and commands people try.

> [!WARNING]
> This project is still being built. Don't open the sensor to the internet until [every go-live check](runbooks/go-live.md) passes.

## What you can see

- **Who connects:** connections per hour, unique addresses and a world map by country.
- **What they try:** the most used logins and commands, and a transcript of each session.
- **Whether the trap is sealed:** a status bar that says "Contained" only when there is fresh proof.
- **What needs a look:** warnings for late logs, a filling disk, new files or a spike in connections, also on your phone.

## How it works

<picture>
<source media="(max-width: 600px)" srcset="docs/how-it-works-phone.svg">
<img src="docs/how-it-works.svg" width="100%" alt="Attackers reach only the sensor, in its own AWS account. The collector, on a private server, copies logs from the sensor every minute. You open the dashboard over a WireGuard VPN. New outbound connections from the sensor must be blocked.">
</picture>

1. **Sensor:** runs [Cowrie](https://github.com/cowrie/cowrie), an open source honeypot, on a server you can throw away and rebuild.
2. **Collector:** connects to the sensor once a minute, copies new log lines and checks every field.
3. **Dashboard:** shows the results. It can only read, never change anything.

## Designed to be safe

- **The way out is blocked, so attackers can't use it to reach others.** The cloud firewall must block every new outbound connection from the sensor.
- **The sensor can't reach your data.** The collector always connects to the sensor, never the other way around.
- **The dashboard stays private.** It is reachable only over WireGuard, a VPN.
- **Attacker addresses stay with you.** Countries are looked up in a file on your own server. Refresh it weekly with `collector/update-geo.sh`.

The [AWS setup](infra/README.md) creates the firewall and network rules. The [go-live checks](runbooks/go-live.md) test them.

## Status

| Part | State |
| --- | --- |
| Collector, API and dashboard page | Written, with tests |
| Cowrie settings | Written, and tried with Cowrie 3.1.14 |
| Docker setup | Written, and run end to end on one computer with stand-ins for AWS |
| AWS setup ([`infra/`](infra/README.md)) | Written and tested without AWS. Not yet used on a real account |
| Reading AWS flow logs | Written, with tests. Not yet tried with real flow logs |
| Phone alerts | Written, and tried with ntfy 2.41.0 |

Until flow logs (AWS's record of network traffic) are connected, the dashboard says "Not confirmed" instead of "Contained". That is intended.

## Try it on your computer

You need Python 3.12 or later, Node 24 and PostgreSQL. This runs the dashboard only. It doesn't start a honeypot or open anything to the internet.

Replace `PASSWORD` with your PostgreSQL password in each command.

**1. Get the code and install what it needs**

```sh
git clone https://github.com/D-amian101/Winnie-The-Pooh.git
cd Winnie-The-Pooh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

**2. Run the tests**

```sh
TEST_DATABASE_URL=postgresql://postgres:PASSWORD@127.0.0.1/postgres .venv/bin/pytest -q
```

> [!CAUTION]
> The tests delete and recreate a database called `honeypot_test`, and the `collector` and `dashboard` database users. Never point them at a real honeypot database.

**3. Build the dashboard page**

```sh
(cd dashboard/web && npm ci && npm run build)
```

<details>
<summary><b>4. Open the dashboard</b> (it starts empty)</summary>

<br>

Create a database. The tests leave the two database users behind, so the first `psql` command removes them.

```sh
export DB=postgresql://postgres:PASSWORD@127.0.0.1
psql $DB/postgres -c "DROP DATABASE IF EXISTS honeypot_test" -c "DROP ROLE IF EXISTS collector" -c "DROP ROLE IF EXISTS dashboard"
psql $DB/postgres -c "CREATE DATABASE honeypot"
psql $DB/honeypot -f db/schema.sql
psql $DB/honeypot -v cpw=PASSWORD -v dpw=PASSWORD -f db/roles.sql
```

Start it:

```sh
cd dashboard/api
DATABASE_URL=postgresql://dashboard:PASSWORD@127.0.0.1/honeypot WEB_DIR=../web/dist ../../.venv/bin/uvicorn main:app
```

Then open <http://127.0.0.1:8000>. Press `Ctrl+C` to stop it.

To run the tests again later, first delete this database with `DROP DATABASE honeypot`.

</details>

## Contributing

Help is welcome, and the unfinished rows under [Status](#status) are a good place to start. [CONTRIBUTING.md](CONTRIBUTING.md) explains how.

- **Never commit** real logs, captured files, server addresses, keys, `.env` or OpenTofu state. Tests use made-up events and addresses reserved for documentation.
- **Found a security problem?** Report it privately, as [SECURITY.md](SECURITY.md) explains.

## License

[MIT](LICENSE). Data and code from others keep their own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).
