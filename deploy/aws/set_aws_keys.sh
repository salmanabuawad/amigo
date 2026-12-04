#!/usr/bin/env bash
# Store an AWS IAM access key for the deploy tools in ~/.aws/credentials (profile "amigo"), without showing it.
#   bash deploy/aws/set_aws_keys.sh [region]          # default region: il-central-1 (Tel Aviv)
# Use an IAM user with only the AmazonEC2FullAccess policy, and delete its key when the deployment is done.
set -euo pipefail
REGION=${1:-il-central-1}
read -rp  "AWS Access key ID (AKIA...): " ID
read -rsp "AWS Secret access key (hidden): " SECRET; echo
case "$ID" in AKIA*|ASIA*) ;; *) echo "that is not an IAM access key ID (AKIA...); nothing changed"; exit 1 ;; esac
[ ${#SECRET} -ge 30 ] || { echo "the secret looks too short; nothing changed"; exit 1; }
mkdir -p ~/.aws && chmod 700 ~/.aws
AWS_ID="$ID" AWS_SECRET="$SECRET" AWS_REGION_="$REGION" python3 - <<'PY'
import configparser, os, pathlib
home = pathlib.Path.home() / ".aws"
for name, section, values in (
        ("credentials", "amigo", {"aws_access_key_id": os.environ["AWS_ID"],
                                   "aws_secret_access_key": os.environ["AWS_SECRET"]}),
        ("config", "profile amigo", {"region": os.environ["AWS_REGION_"], "output": "json"})):
    p = home / name
    c = configparser.ConfigParser()
    c.read(p)
    c[section] = values
    with open(p, "w") as f:
        c.write(f)
    p.chmod(0o600)
PY
unset ID SECRET
echo "saved (profile amigo, region $REGION); checking:"
~/.local/bin/aws --profile amigo sts get-caller-identity --query Arn --output text
