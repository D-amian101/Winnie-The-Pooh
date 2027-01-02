# Setting up AWS

> **Nothing here runs by itself.** AWS starts charging when you run `tofu apply` or `build-image.sh`. Expect about $30 a month plus data traffic in Northern Virginia. The setup mails you near a budget, but AWS does not stop at it.

OpenTofu reads the files in these folders and creates what they describe. `tofu plan` only shows what would happen. `tofu apply` asks first, then does it.

| Folder | What it makes | AWS account |
| --- | --- | --- |
| `monitor/` | The private server with the dashboard, and storage for AWS's traffic records | Your monitoring account |
| `image/` | A temporary server that prepares the sensor's disk image, then is deleted | The sensor account |
| `sensor/` | The exposed server, its locks and its traffic recorder | The sensor account |

OpenTofu writes what it made into `terraform.tfstate` files on your computer. Back them up somewhere private. Git ignores them, because they hold addresses and account numbers.

## Before you start

- Two AWS accounts. The sensor's account must hold nothing else.
- On your own computer: [OpenTofu](https://opentofu.org/docs/intro/install/), the [AWS command line tool](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) and [WireGuard](https://www.wireguard.com/install/).
- Sign-ins named `honeypot-monitor` and `honeypot-sensor`, made with `aws configure sso --profile NAME` or `aws configure --profile NAME`.

In each folder, copy `terraform.tfvars.example` to `terraform.tfvars` and fill it in.

## 1. The monitoring server

1. In the WireGuard app on your computer, add an empty tunnel. Copy its **public key** into `vpn_devices`.
2. Create the server:
   ```sh
   cd infra/monitor && tofu init && tofu apply
   ```
3. After about three minutes, run `infra/report.sh monitor`. It prints the server's VPN public key.
4. Finish the tunnel in the WireGuard app, then switch it on:
   ```ini
   [Interface]
   PrivateKey = (already there, leave it)
   Address = 10.99.0.2/32

   [Peer]
   PublicKey = (from step 3)
   Endpoint = (monitor_ip from tofu output):51820
   AllowedIPs = 10.99.0.1/32
   PersistentKeepalive = 25
   ```
5. Sign in with `ssh ubuntu@10.99.0.1`, then:
   ```sh
   git clone https://github.com/D-amian101/Winnie-The-Pooh.git honeypot && cd honeypot && ./setup.sh
   ```
   Save what it prints in your password manager.

## 2. The sensor, still closed

1. On your own computer, make your own copies of the example settings, and change the hostname and logins:
   ```sh
   mkdir -p sensor/local && cp sensor/cowrie.cfg sensor/userdb.txt sensor/local/
   ```
2. Put the `collector_public_key` line from `setup.sh` into `infra/image/terraform.tfvars`, then run `infra/build-image.sh`. It takes about 10 minutes.
3. Fill in `infra/sensor/terraform.tfvars` from `tofu output` in `infra/monitor`. Leave `open_to_internet = false`. Then:
   ```sh
   cd infra/sensor && tofu init && tofu apply
   ```
4. After about three minutes, run `infra/report.sh sensor`. Every outbound test must say `blocked`, and the last line must be `READY`. If anything got out, Cowrie is not started.
5. On the monitoring server, put the line it prints into `secrets/known_hosts` (`nano secrets/known_hosts`), and put `sensor_host` and `flow_logs` from `tofu output` into `.env`.
6. Start everything there with `docker compose up -d --build`, and open `https://10.99.0.1`. Your browser warns about the certificate the first time, because the server made it itself. Inside the VPN that is expected.

## 3. Open it

Only when every check in [runbooks/go-live.md](../runbooks/go-live.md) passes: set `open_to_internet = true` and run `tofu apply` in `infra/sensor`.

## Every week: replace the sensor

A hijacked server can hide. A new one can't be hijacked yet.

```sh
infra/build-image.sh
cd infra/sensor && tofu apply
```

The address stays the same, but the server gets a new key. Run `infra/report.sh sensor` and replace the line in `secrets/known_hosts` on the monitoring server, then run `docker compose restart collector` there. Until you do, the collector refuses to connect. Read the report soon, before a visitor could break in and change it. To be sure, set `open_to_internet = false` first and open it again afterwards.

## Remove everything

Run `tofu destroy` in `infra/sensor`, then in `infra/monitor`. AWS won't delete the storage while it holds files, so empty the bucket in the AWS console first. Saved images stay, under **EC2 > AMIs**.

## Phone alerts

Install the [ntfy](https://ntfy.sh) app and subscribe to the topic that `setup.sh` printed. Alerts hold no captured text and no addresses, but they do pass through ntfy.sh, a free public service. Anyone who knows the topic can read them. To keep them on your own server, run ntfy yourself and change `NTFY_URL`.
