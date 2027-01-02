#!/bin/bash
# Make a new sensor image in the sensor's AWS account. Takes about 10 minutes.
# It starts a temporary server, saves it as an image, then deletes the server.
set -euo pipefail
cd "$(dirname "$0")"
for f in cowrie.cfg userdb.txt; do
  [ -f ../sensor/local/$f ] || { echo "Missing sensor/local/$f. Copy sensor/$f there and change it." >&2; exit 1; }
  if cmp -s ../sensor/$f ../sensor/local/$f; then
    echo "sensor/local/$f is still the public example. Change it first." >&2; exit 1
  fi
done

cleanup() { echo "Deleting the temporary server..."; tofu -chdir=image destroy -auto-approve > /dev/null || echo "COULD NOT DELETE IT. Run: tofu -chdir=infra/image destroy" >&2; }
trap cleanup EXIT
tofu -chdir=image init -input=false > /dev/null
tofu -chdir=image apply -input=false -auto-approve
id=$(tofu -chdir=image output -raw instance_id)
AWS_REGION=$(tofu -chdir=image output -raw region); AWS_PROFILE=$(tofu -chdir=image output -raw aws_profile)
export AWS_REGION AWS_PROFILE

echo "Installing. The server turns itself off when it is ready..."
for i in $(seq 80); do
  state=$(aws ec2 describe-instances --instance-ids "$id" --query 'Reservations[0].Instances[0].State.Name' --output text)
  [ "$state" = stopped ] && break
  if [ "$i" = 80 ]; then
    echo "It did not finish within 20 minutes. Its last messages:" >&2
    aws ec2 get-console-output --latest --instance-id "$id" --output text | tail -30 >&2
    exit 1
  fi
  sleep 15
done

image=$(aws ec2 create-image --instance-id "$id" --name "honeypot-sensor-$(date -u +%Y%m%d-%H%M%S)" --query ImageId --output text)
echo "Saving image $image..."
aws ec2 wait image-available --image-ids "$image" || aws ec2 wait image-available --image-ids "$image"
echo "image_id = \"$image\"" > sensor/image.auto.tfvars
echo "Done. infra/sensor will use $image. Delete older images in the AWS console to save a few cents."
