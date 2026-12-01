#!/bin/bash
# EC2 user data: runs once, as root, the first time the instance boots.
# Installs Docker Engine from Docker's apt repository on Ubuntu, as in
# DS2022 Class 09 (user_data_docker.sh) and
# https://docs.docker.com/engine/install/ubuntu/, and lets the ubuntu user
# run docker. Used by launch.sh (--user-data file://ec2/user_data.sh).

set -euo pipefail

# 1. Tools for adding the Docker repository
apt-get update -y
apt-get install -y ca-certificates curl

# 2. Docker's signing key and apt repository
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

# 3. Docker Engine and CLI; the docker service starts on its own
apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io

# 4. Let the ubuntu user run docker without sudo
usermod -aG docker ubuntu
