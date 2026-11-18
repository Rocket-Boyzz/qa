#!/usr/bin/env bash
# 표준 입력으로 받은 셸 명령을 AWS SSM(AWS-RunShellScript)으로 dev backend 서버에서 실행하고, 서버의 표준 출력을 그대로 낸다.
# 서버에서 실패하면 서버의 표준 오류를 보이고 1로 끝난다. 첫 인자는 SSM 명령 설명(기록용)이다.
# scripts/dev_cleanup.sh(QA 데이터 지우기)와 scripts/metrics_summary.py(dev Prometheus 읽기)가 쓴다.
#
# 필요한 값: BACKEND_INSTANCE_ID, AWS_REGION(기본 ap-northeast-2), AWS 키(AWS_ACCESS_KEY_ID·AWS_SECRET_ACCESS_KEY). aws CLI·python3.
# 키에는 그 인스턴스에 ssm:SendCommand(AWS-RunShellScript)·ssm:GetCommandInvocation 권한이 있어야 한다.
# SSM은 표준 출력을 24,000자까지만 돌려준다. 긴 출력은 서버에서 줄여서 낸다.
#   echo uptime | scripts/dev_ssm.sh "qa uptime"
set -euo pipefail

: "${BACKEND_INSTANCE_ID:?BACKEND_INSTANCE_ID가 없습니다}"
region="${AWS_REGION:-ap-northeast-2}"
remote="$(cat)"

params="$(python3 -I -c 'import json, sys; print(json.dumps({"commands": [sys.argv[1]], "executionTimeout": ["300"]}))' "$remote")"
command_id="$(aws ssm send-command --region "$region" --instance-ids "$BACKEND_INSTANCE_ID" \
  --document-name AWS-RunShellScript --comment "${1:-qa}" --parameters "$params" \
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
  echo "서버 명령 실패($status):" >&2
  aws ssm get-command-invocation --region "$region" --command-id "$command_id" --instance-id "$BACKEND_INSTANCE_ID" \
    --query StandardErrorContent --output text >&2
  exit 1
fi
