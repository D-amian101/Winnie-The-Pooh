# Before opening the sensor to the internet

Do these with `open_to_internet = false`, so only the collector can reach the sensor. OpenTofu sets most of this up. Check it anyway.

## In AWS and on your computer

- [ ] The sensor's AWS account holds nothing else, and both accounts have a budget alert. Confirm that you can receive its mails.
- [ ] `sensor/local/` has your own hostname and logins. The examples are public.
- [ ] In the AWS console, the security group `honeypot-sensor` has **no** outbound rules.
- [ ] `infra/report.sh sensor` says `blocked` for every test and ends with `READY`.
- [ ] The host key in `secrets/known_hosts` came from that report, not from the first connection.

## On the dashboard and your phone

- [ ] The dashboard says "Contained", and the blocked attempts from the sensor's own test are counted. This can take 15 minutes.
- [ ] Your phone got "Phone alerts are on".
- [ ] `docker compose stop collector` shows "Log pull is late" within 5 minutes, and your phone hears about it a few minutes later. Start it again with `docker compose start collector`.
- [ ] A port scan of the monitoring server from outside the VPN finds nothing: `nmap -Pn ADDRESS`.

## Practice

- [ ] You have followed [shutdown.md](shutdown.md) once, and replaced the sensor once.
