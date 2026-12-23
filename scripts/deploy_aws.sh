#!/usr/bin/env bash
# Put the project online on AWS: one small server behind CloudFront (which gives the https link).
#
# Run it in AWS CloudShell (the terminal icon in the AWS console; works in a phone browser):
#   curl -fsSLO https://raw.githubusercontent.com/AnshDarji/dellivery-ndr-rescue/main/scripts/deploy_aws.sh
#   bash deploy_aws.sh             first time: asks for the keys, then creates everything
#   bash deploy_aws.sh update      load the newest code from main
#   bash deploy_aws.sh spare       save the spare AI keys, from .env in this folder or typed; then run update
#   bash deploy_aws.sh status      is it up?
#   bash deploy_aws.sh login       show the console login again
#   bash deploy_aws.sh logs        last lines of the server log
#   bash deploy_aws.sh delete      remove everything
#
# New AWS accounts sometimes may not use CloudFront until AWS has checked them. Then the script goes on
# without it: the server gets its own certificate for a free name (sslip.io) and faces the internet itself.
#
# Keys are stored encrypted in AWS Parameter Store. The server has no open SSH port and, with
# CloudFront, accepts web traffic only from there. Running it twice is safe: it reuses what already exists.
set -euo pipefail

NAME=ndr-rescue
REPO=https://github.com/AnshDarji/dellivery-ndr-rescue.git
export AWS_PAGER="" AWS_DEFAULT_OUTPUT=text
REGION=${AWS_REGION:-$(aws configure get region)}
export AWS_REGION=$REGION
PARAM=/$NAME/env

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
none() { [[ -z "$1" || "$1" == "None" ]]; }

server_id() {
  aws ec2 describe-instances --filters "Name=tag:Name,Values=$NAME" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
    --query 'Reservations[0].Instances[0].InstanceId'
}
site() { aws cloudfront list-distributions --query "DistributionList.Items[?Comment=='$NAME'].[Id,DomainName] | [0]"; }

address() {  # the public name: CloudFront if there is one, else our own
  local name ip
  read -r _ name <<<"$(site)"
  if none "$name"; then
    ip=$(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME" --query 'Addresses[0].PublicIp')
    name="${ip//./-}.sslip.io"
  fi
  echo "$name"
}

on_server() {
  local id command status
  id=$(server_id)
  command=$(aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript --timeout-seconds 900 \
    --parameters "$(jq -n --arg c "$1" '{commands: [$c], executionTimeout: ["900"]}')" --query Command.CommandId)
  for _ in $(seq 180); do
    sleep 5
    status=$(aws ssm get-command-invocation --command-id "$command" --instance-id "$id" --query Status 2>/dev/null || echo Pending)
    case $status in Success|Failed|Cancelled|TimedOut) break ;; esac
  done
  aws ssm get-command-invocation --command-id "$command" --instance-id "$id" --query '[StandardOutputContent,StandardErrorContent]' | tail -n 40
  [[ $status == Success ]]
}

restart_with_newest() {  # AWS may refuse commands on a new account; then the server loads everything itself at each start
  local id data domain
  id=$(server_id); domain=$(address)
  say "AWS does not pass commands to the server. Restarting it instead; the site is away for a few minutes."
  data=$(printf '%s\n' 'Content-Type: multipart/mixed; boundary="//"' 'MIME-Version: 1.0' '' '--//' \
    'Content-Type: text/cloud-config; charset="us-ascii"' '' '#cloud-config' 'cloud_final_modules:' '- [scripts-user, always]' '' '--//' \
    'Content-Type: text/x-shellscript; charset="us-ascii"' '' '#!/bin/bash' 'export HOME=/root PATH=$PATH:/snap/bin' "$load_and_start" '' '--//--' | base64 | tr -d '\r\n')
  aws ec2 stop-instances --instance-ids "$id" >/dev/null
  aws ec2 wait instance-stopped --instance-ids "$id"
  aws ec2 modify-instance-attribute --instance-id "$id" --attribute userData --value "$data" \
    || say "The new start instructions were refused; starting the server as it was."
  aws ec2 start-instances --instance-ids "$id" >/dev/null
  for _ in $(seq 60); do
    if curl -fsS -m 10 "https://$domain/health" >/dev/null 2>&1; then say "Back: https://$domain (the newest code follows within a few minutes)"; return 0; fi
    printf .; sleep 10
  done
  say "Not up yet. Look at: bash deploy_aws.sh status"; return 1
}

load_and_start="cd /opt/app && git pull -q --ff-only \
&& aws ssm get-parameter --region $REGION --name $PARAM --with-decryption --query Parameter.Value --output text > .env && chmod 600 .env \
&& docker compose up -d --build 2>&1 | tail -n 5 && docker image prune -f >/dev/null && curl -fsS --retry 30 --retry-delay 3 --retry-all-errors localhost:\$(grep ^PORT= .env | cut -d= -f2)/health"

case ${1:-create} in
  update)
    say "Loading the newest code"
    on_server "$load_and_start" || restart_with_newest
    exit ;;
  spare)
    in_file() { [[ -f .env ]] && sed -n "s/^$1=//p" .env | tail -n 1 | tr -d "\r\"' " || true; }
    groq=$(in_file GROQ_API_KEY_SPARE) gemini=$(in_file GEMINI_API_KEY_SPARE)
    [[ -n $groq$gemini ]] || { read -rsp "Spare Groq key: " groq; echo; read -rsp "Spare Gemini key: " gemini; echo; }
    now=$(aws ssm get-parameter --name "$PARAM" --with-decryption --query Parameter.Value | tr -d '\r' | grep -v '_API_KEY_SPARE=')
    [[ $now == *SECRET_KEY=* && -n $groq$gemini ]] || { echo "Nothing was changed: no spare key given, or the settings could not be read."; exit 1; }
    aws ssm put-parameter --name "$PARAM" --type SecureString --overwrite --value "$now
GROQ_API_KEY_SPARE=$groq
GEMINI_API_KEY_SPARE=$gemini" >/dev/null
    say "Saved. Now run: bash deploy_aws.sh update"; exit ;;
  login)
    aws ssm get-parameter --name "$PARAM" --with-decryption --query Parameter.Value | grep '^CONSOLE_' ; exit ;;
  logs) on_server "tail -n 15 /var/log/cloud-init-output.log; cd /opt/app && docker compose logs --tail 25 app"; exit ;;
  status)
    domain=$(address)
    echo "Link: https://$domain"
    curl -fsS -m 20 "https://$domain/health" && echo; exit ;;
  delete)
    read -rp "This deletes the live site and its data. Type delete to go on: " sure
    [[ $sure == delete ]] || exit 1
    id=$(server_id)
    if ! none "$id"; then aws ec2 terminate-instances --instance-ids "$id" >/dev/null; aws ec2 wait instance-terminated --instance-ids "$id"; fi
    for ip in $(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME" --query 'Addresses[].AllocationId'); do aws ec2 release-address --allocation-id "$ip"; done
    aws ssm delete-parameter --name "$PARAM" || true
    read -r dist _ <<<"$(site)"
    if none "$dist"; then say "Everything is gone."; else say "Server and keys are gone. Last step by hand: disable and delete CloudFront distribution $dist in the AWS console."; fi
    exit ;;
  create) ;;
  *) echo "Use: create, update, spare, status, login, logs or delete"; exit 1 ;;
esac

say "Region: $REGION"

# 1. A fixed address, needed before CloudFront can point at it
ip=$(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME" --query 'Addresses[0].PublicIp')
if none "$ip"; then
  ip=$(aws ec2 allocate-address --domain vpc --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=Name,Value=$NAME}]" --query PublicIp)
fi
allocation=$(aws ec2 describe-addresses --public-ips "$ip" --query 'Addresses[0].AllocationId')
suffix=$([[ $REGION == us-east-1 ]] && echo compute-1 || echo "$REGION.compute")
origin="ec2-${ip//./-}.$suffix.amazonaws.com"

# 2. CloudFront: https for visitors, no caching except for the built page files
read -r _ domain <<<"$(site)"
if none "$domain"; then
  say "Creating the https address"
  no_cache=4135ea2d-6df8-44a3-9df3-4b5a84be39ad   # AWS managed policy: CachingDisabled
  cache=658327ea-f89d-4fab-a63d-7e88639e58f6      # AWS managed policy: CachingOptimized
  forward=216adef6-5c7f-47e4-b989-5492eafa07d3    # AWS managed policy: AllViewer
  if ! domain=$(aws cloudfront create-distribution --query Distribution.DomainName --distribution-config "$(jq -n \
    --arg name "$NAME" --arg origin "$origin" --arg no "$no_cache" --arg yes "$cache" --arg fwd "$forward" '
    def rule($policy; $methods): {TargetOriginId: "server", ViewerProtocolPolicy: "redirect-to-https", Compress: true, CachePolicyId: $policy,
      AllowedMethods: {Quantity: ($methods|length), Items: $methods, CachedMethods: {Quantity: 2, Items: ["GET","HEAD"]}}};
    {CallerReference: ($name + "-1"), Comment: $name, Enabled: true, PriceClass: "PriceClass_All", HttpVersion: "http2and3",
     Origins: {Quantity: 1, Items: [{Id: "server", DomainName: $origin, CustomOriginConfig:
       {HTTPPort: 80, HTTPSPort: 443, OriginProtocolPolicy: "http-only", OriginReadTimeout: 60, OriginKeepaliveTimeout: 60}}]},
     DefaultCacheBehavior: (rule($no; ["GET","HEAD","OPTIONS","PUT","PATCH","POST","DELETE"]) + {OriginRequestPolicyId: $fwd}),
     CacheBehaviors: {Quantity: 1, Items: [rule($yes; ["GET","HEAD"]) + {PathPattern: "/assets/*"}]}}')"); then
    say "CloudFront is not available on this account (see the message above). Going on without it."
    domain=$(address)
  fi
fi
direct=$([[ $domain == *.sslip.io ]] && echo yes || true)
echo "https://$domain"

# 3. Settings and keys
if ! aws ssm get-parameter --name "$PARAM" >/dev/null 2>&1; then
  say "Keys. Nothing you type is shown. Press Enter to skip one."
  read -rsp "TMS key (skip to create a new sandbox key): " tms; echo
  read -rsp "Groq key: " groq; echo
  read -rsp "Gemini key: " gemini; echo
  tms_url=https://d2fx6o52qv8n2b.cloudfront.net
  if [[ -z $tms ]]; then
    tms=$(curl -fsS "$tms_url/v1/sandbox/tenants" -H 'Content-Type: application/json' -d '{"name":"ndr-rescue-live"}' | jq -r '.api_key // empty')
    [[ -n $tms ]] || { echo "The courier sandbox gave no key. Please run this again."; exit 1; }
  fi
  password=$(openssl rand -hex 5)
  aws ssm put-parameter --name "$PARAM" --type SecureString --value "TMS_BASE_URL=$tms_url
TMS_API_KEY=$tms
EVAL_HOOKS_ENABLED=true
GROQ_API_KEY=$groq
GEMINI_API_KEY=$gemini
CONSOLE_USER=ops
CONSOLE_PASSWORD=$password
SECRET_KEY=$(openssl rand -hex 32)
OPTOUT_SCOPE=shipment
AUTO_CONTACT_HOURS=2
PUBLIC_URL=https://$domain
$([[ $direct ]] && printf 'PORT=8080\nCOMPOSE_PROFILES=https\nHTTPS_NAME=%s' "$domain" || echo PORT=80)" >/dev/null
  say "Console login: ops / $password   (write this down for the README)"
fi

# 4. Permission for the server to read exactly that one setting, and to be managed without SSH
if ! aws iam get-role --role-name "$NAME" >/dev/null 2>&1; then
  say "Creating the server's permissions"
  account=$(aws sts get-caller-identity --query Account)
  aws iam create-role --role-name "$NAME" --assume-role-policy-document \
    '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
  aws iam attach-role-policy --role-name "$NAME" --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
  aws iam put-role-policy --role-name "$NAME" --policy-name read-settings --policy-document \
    "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"ssm:GetParameter\",\"Resource\":\"arn:aws:ssm:$REGION:$account:parameter$PARAM\"}]}"
fi
if ! aws iam get-instance-profile --instance-profile-name "$NAME" >/dev/null 2>&1; then
  aws iam create-instance-profile --instance-profile-name "$NAME" >/dev/null
  aws iam add-role-to-instance-profile --instance-profile-name "$NAME" --role-name "$NAME"
  sleep 12  # IAM needs a moment before EC2 can see it
fi

# 5. Firewall: port 80 from CloudFront only, or 80 and 443 from everywhere when there is no CloudFront
vpc=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --query 'Vpcs[0].VpcId')
none "$vpc" && vpc=$(aws ec2 create-default-vpc --query Vpc.VpcId)
group=$(aws ec2 describe-security-groups --filters "Name=group-name,Values=$NAME" "Name=vpc-id,Values=$vpc" --query 'SecurityGroups[0].GroupId')
if none "$group"; then
  group=$(aws ec2 create-security-group --group-name "$NAME" --description "Web traffic for NDR Rescue" --vpc-id "$vpc" --query GroupId)
  if [[ $direct ]]; then
    for port in 80 443; do aws ec2 authorize-security-group-ingress --group-id "$group" --protocol tcp --port "$port" --cidr 0.0.0.0/0 >/dev/null; done
  else
    list=$(aws ec2 describe-managed-prefix-lists --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing --query 'PrefixLists[0].PrefixListId')
    aws ec2 authorize-security-group-ingress --group-id "$group" --ip-permissions "IpProtocol=tcp,FromPort=80,ToPort=80,PrefixListIds=[{PrefixListId=$list}]" >/dev/null
  fi
fi

# 6. The server
id=$(server_id)
if none "$id"; then
  say "Starting the server"
  image=$(aws ssm get-parameter --name /aws/service/canonical/ubuntu/server/24.04/stable/current/arm64/hvm/ebs-gp3/ami-id --query Parameter.Value)
  start=$(mktemp)
  cat > "$start" <<SETUP
#!/bin/bash
set -ex
# Wait until our fixed address is in use: the switch would cut off a download halfway.
for i in \$(seq 60); do [ "\$(curl -s -m 5 https://checkip.amazonaws.com)" = "$ip" ] && break; sleep 3; done
fallocate -l 2G /swap && chmod 600 /swap && mkswap /swap && swapon /swap && echo '/swap none swap sw 0 0' >> /etc/fstab
apt-get -o Acquire::Retries=5 update && apt-get -o Acquire::Retries=5 install -y docker.io docker-compose-v2 docker-buildx git
snap install aws-cli --classic
git clone $REPO /opt/app
export PATH=\$PATH:/snap/bin
$load_and_start
SETUP
  id=$(aws ec2 run-instances --image-id "$image" --instance-type t4g.small --iam-instance-profile "Name=$NAME" --security-group-ids "$group" \
    --metadata-options HttpTokens=required,HttpPutResponseHopLimit=1 --user-data "file://$start" \
    --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=16,VolumeType=gp3,Encrypted=true}' \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME}]" --query 'Instances[0].InstanceId')
  aws ec2 wait instance-running --instance-ids "$id"
fi
aws ec2 associate-address --instance-id "$id" --allocation-id "$allocation" >/dev/null

say "Building on the server. This usually takes several minutes."
for _ in $(seq 80); do
  if curl -fsS -m 10 "https://$domain/health" >/dev/null 2>&1; then say "Live: https://$domain"; exit 0; fi
  printf .; sleep 15
done
say "Not up yet. Look at: bash deploy_aws.sh logs"
exit 1
