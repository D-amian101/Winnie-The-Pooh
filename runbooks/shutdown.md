# If outbound traffic appears, or something looks wrong

1. In the AWS console, remove every inbound rule from the sensor's security group. Confirm it has no outbound rules.
2. If you want evidence, take a snapshot of the disk. Never attach it to a computer you use.
3. Stop the sensor.
4. Check the flow logs for where traffic went. If it reached someone else, contact them and AWS.
5. Find out how it got out before you rebuild. Rebuild from the clean image, never from the old disk.
6. Replace the collector's SSH key and the sensor's host key.
