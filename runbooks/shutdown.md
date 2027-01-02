# If outbound traffic appears, or something looks wrong

1. Close the sensor. In the AWS console, remove every inbound rule from the security group `honeypot-sensor`. Confirm that it has no outbound rules.
2. If you want evidence, take a snapshot of the disks. Never attach them to a computer you use.
3. Stop the sensor.
4. Check the flow logs for where traffic went. If it reached someone else, contact them and AWS.
5. Find out how it got out before you rebuild. Then set `open_to_internet = false` and replace the sensor from a new image, never from the old disk.
6. Replace the collector's SSH key too. On the monitoring server:
   ```sh
   sudo rm -f secrets/sensor_key secrets/sensor_key.pub
   ssh-keygen -q -t ed25519 -N "" -C collector -f secrets/sensor_key
   sudo chown 10001:10001 secrets/sensor_key
   cat secrets/sensor_key.pub
   ```
   Put the line it prints into `infra/image/terraform.tfvars` and build a new image. Then run `docker compose restart collector`.

The dashboard and your phone keep warning until you say it is dealt with. On the monitoring server, this clears it:

```sh
docker compose exec db psql -U postgres honeypot -c "DELETE FROM egress WHERE allowed > 0"
```
