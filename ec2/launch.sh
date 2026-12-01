#!/bin/bash
# Launch an Ubuntu EC2 instance (amd64) with Docker, installed at first boot by
# ec2/user_data.sh. Adapted from DS2022 Class 09, launch-ec2-docker.sh.
# The pipeline needs no AWS access, so the instance gets no IAM role.
#
# Run on your computer, from the repository root, with fresh Learner Lab
# credentials in ~/.aws/credentials:
#   bash ec2/launch.sh

set -euo pipefail

# Ubuntu Server 26.04 LTS in us-east-1, the same AMI as in Class 07 and 09
AMI=ami-0b6d9d3d33ba97d99
USER_DATA="ec2/user_data.sh"

# Reuse the SSH security group from Class 07 by name; create it if missing
SG_NAME=launch-wizard-1
SG=$(aws ec2 describe-security-groups \
  --filters "Name=group-name,Values=$SG_NAME" \
  --query 'SecurityGroups[0].GroupId' --output text)
if [ "$SG" = "None" ]; then
  SG=$(aws ec2 create-security-group \
    --group-name "$SG_NAME" \
    --description "SSH from anywhere" \
    --query 'GroupId' --output text)
  aws ec2 authorize-security-group-ingress \
    --group-id "$SG" --protocol tcp --port 22 --cidr 0.0.0.0/0 > /dev/null
  echo "Created security group $SG_NAME"
fi

# t3.micro is an Intel/AMD (amd64) instance; IMDSv2 only; 20 GB disk for images
IID=$(aws ec2 run-instances \
  --image-id "$AMI" \
  --instance-type t3.micro \
  --key-name vockey \
  --security-group-ids "$SG" \
  --metadata-options "HttpTokens=required,HttpEndpoint=enabled" \
  --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=20,VolumeType=gp3}' \
  --user-data "file://$USER_DATA" \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=penguins-etl}]' \
  --query 'Instances[0].InstanceId' --output text)
echo "Launched instance: $IID"

aws ec2 wait instance-running --instance-ids "$IID"
IP=$(aws ec2 describe-instances --instance-ids "$IID" \
  --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)

echo "Running, public IP address: $IP"
echo "Run the pipeline on it and save the session log:"
echo "  ssh -i ~/.ssh/labsuser.pem ubuntu@$IP 'bash -s' < ec2/run_on_ec2.sh | tee assets/ec2-run.txt"
echo "Copy the results back:"
echo "  scp -i ~/.ssh/labsuser.pem -r ubuntu@$IP:penguins-run/output assets/ec2-output"
echo "Terminate with:"
echo "  aws ec2 terminate-instances --instance-ids $IID"
