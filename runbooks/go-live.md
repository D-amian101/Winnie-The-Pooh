# Before opening the sensor to the internet

Do these with only the admin port open, and only to the collector's address.

- [ ] The AWS account holds nothing else, and has a billing alert.
- [ ] `sensor/local/` has your own copies of `cowrie.cfg` and `userdb.txt`, with a new hostname and logins. The examples are public.
- [ ] The security group has **no** outbound rules. New groups allow all outbound, so remove that rule.
- [ ] DNS support is off for the VPC. Security groups can't block Amazon DNS.
- [ ] The instance metadata service is off, and the server has no IAM role.
- [ ] From the sensor, web, DNS and ping requests to the internet all fail.
- [ ] The sensor can't reach the monitoring server.
- [ ] `/srv/cowrie/var` is on its own small disk, owned by user 999.
- [ ] `/usr/local/bin/read-log` is owned by root, and the collector's key can run nothing else.
- [ ] The sensor's host key was copied into `secrets/known_hosts` by hand, not accepted on first use.
- [ ] A blocked outbound attempt shows on the dashboard.
- [ ] Stopping the collector shows "Log pull is late" within 5 minutes.
- [ ] A login as `<b>test</b>` shows as plain text.
- [ ] A port scan of the monitoring server finds no web page.
- [ ] You have shut the sensor down and rebuilt it once, for practice.
