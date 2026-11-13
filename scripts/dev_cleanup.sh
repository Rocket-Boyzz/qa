#!/usr/bin/env bash
# QA 테스트가 dev에 만든 데이터를 지운다(scripts/dev_cleanup.sql). dev DB는 backend 서버에서만 접속되므로
# AWS SSM으로 backend 서버에 명령을 보내, 서버 .env의 DB 접속 정보로 psql을 실행하고 지운 이미지 파일을 S3에서 지운다.
# Test dev 마지막 단계가 부른다. 손으로도 돌릴 수 있다(docs/test-env.md "테스트 데이터 지우기").
#
# 필요한 값: BACKEND_INSTANCE_ID, AWS_REGION(기본 ap-northeast-2), AWS 키(AWS_ACCESS_KEY_ID·AWS_SECRET_ACCESS_KEY). aws CLI·python3.
# 키에는 그 인스턴스에 ssm:SendCommand(AWS-RunShellScript)·ssm:GetCommandInvocation 권한이 있어야 한다.
set -euo pipefail

: "${BACKEND_INSTANCE_ID:?BACKEND_INSTANCE_ID가 없습니다}"
region="${AWS_REGION:-ap-northeast-2}"
here="$(cd "$(dirname "$0")" && pwd)"
sql_b64="$(base64 < "$here/dev_cleanup.sql" | tr -d '\n')"

# 서버에서 실행할 명령. 비밀값(.env)은 서버 밖으로 나오지 않는다. 출력에는 표별 지운 행 수와 S3 결과만 남긴다.
remote=$(cat <<EOF
set -euo pipefail
cd /opt/naeil-dev/backend
val() { grep -E "^\$1=" .env | tail -n 1 | cut -d= -f2-; }
url="\$(val DB_URL)"; url="\${url#jdbc:}"; url="\${url%%\?*}"
export PGUSER="\$(val DB_USERNAME)" PGPASSWORD="\$(val DB_PASSWORD)"
bucket="\$(val S3_BUCKET)"; s3_region="\$(val S3_REGION)"
out="\$(printf %s '$sql_b64' | base64 -d | docker run --rm -i -q -e PGUSER -e PGPASSWORD public.ecr.aws/docker/library/postgres:17-alpine psql "\$url" -X -q)"
printf '%s\n' "\$out" | grep '^COUNT' || echo 'COUNT	(지운 행 없음)	0'
removed=0; failed=0
for key in \$(printf '%s\n' "\$out" | awk -F'\t' '\$1=="S3KEY"{print \$2}'); do
  if [ -n "\$bucket" ] && aws s3 rm --quiet --region "\${s3_region:-$region}" "s3://\$bucket/\$key"; then removed=\$((removed+1)); else failed=\$((failed+1)); fi
done
echo "S3	removed=\$removed	failed=\$failed"
EOF
)

params="$(python3 -I -c 'import json, sys; print(json.dumps({"commands": [sys.argv[1]], "executionTimeout": ["300"]}))' "$remote")"
command_id="$(aws ssm send-command --region "$region" --instance-ids "$BACKEND_INSTANCE_ID" \
  --document-name AWS-RunShellScript --comment "qa dev cleanup" --parameters "$params" \
  --query Command.CommandId --output text)"

for _ in $(seq 1 60); do
  sleep 5
  status="$(aws ssm get-command-invocation --region "$region" --command-id "$command_id" \
    --instance-id "$BACKEND_INSTANCE_ID" --query Status --output text 2>/dev/null || echo Pending)"
  case "$status" in Pending|InProgress|Delayed) continue ;; esac
  break
done

aws ssm get-command-invocation --region "$region" --command-id "$command_id" --instance-id "$BACKEND_INSTANCE_ID" \
  --query StandardOutputContent --output text
if [ "$status" != Success ]; then
  echo "정리 실패($status):" >&2
  aws ssm get-command-invocation --region "$region" --command-id "$command_id" --instance-id "$BACKEND_INSTANCE_ID" \
    --query StandardErrorContent --output text >&2
  exit 1
fi
