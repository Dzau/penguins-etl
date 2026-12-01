#!/bin/bash
# Runs ON the EC2 instance (sent over ssh by the command that launch.sh prints).
# Prints which instance this is, then pulls the image from ghcr.io (no build,
# no clone), runs the pipeline with output/ mounted, shows the saved files,
# and runs the tests in the container.

set -euo pipefail
exec 2>&1  # one stream, so the saved log keeps messages in order

IMAGE=ghcr.io/dzau/penguins-etl:1.0.1

step() { printf '\n$ %s\n' "$*"; }

echo "== Waiting for the Docker install (user data) to finish"
cloud-init status --wait > /dev/null
echo "cloud-init: done"

echo
echo "== Which machine is this? (EC2 instance metadata, IMDSv2)"
TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 60")
for key in instance-id instance-type placement/availability-zone public-ipv4; do
  printf '%-26s %s\n' "$key" "$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" \
    "http://169.254.169.254/latest/meta-data/$key")"
done
printf '%-26s %s\n' "architecture" "$(uname -m)"
printf '%-26s %s\n' "date (UTC)" "$(date -u '+%Y-%m-%d %H:%M:%S')"

# sg docker: the ubuntu user joined the docker group during this boot
step docker --version
sg docker -c "docker --version"

mkdir -p ~/penguins-run/output
cd ~/penguins-run

step docker run --rm --user "\$(id -u):\$(id -g)" -v "\$PWD/output:/app/output" $IMAGE
sg docker -c "docker run --rm --user $(id -u):$(id -g) -v '$PWD/output:/app/output' $IMAGE"

step ls -l output
ls -l output

step cat output/mass_by_species_island.csv
cat output/mass_by_species_island.csv

step cat output/run_metrics.json
cat output/run_metrics.json

step docker run --rm $IMAGE pytest -q
sg docker -c "docker run --rm $IMAGE pytest -q"
