#!/usr/bin/env bash
# QA 테스트 환경을 띄우고 내린다(ROC-72). 설명은 docs/test-env.md.
#   scripts/test-env.sh up     서비스 빌드·기동(헬스체크 통과까지 대기) + 테스트 데이터 적재
#   scripts/test-env.sh down   컨테이너와 DB 데이터를 모두 지움
set -euo pipefail
cd "$(dirname "$0")/.."

compose() { docker compose -f docker-compose.test.yml --env-file .env.test "$@"; }
envval() { sed -n "s/^$1=//p" .env.test; }

case "${1:-}" in
  up)
    if [ ! -f .env.test ]; then
      # 비밀값은 처음 띄울 때 무작위로 만든다(커밋하지 않는다, .gitignore). pytest는 이 파일을 읽어 같은 DB·서명 키를 쓴다.
      port="${DB_PORT:-5432}"
      pw="$(openssl rand -hex 16)"
      (umask 077 && printf 'DB_PORT=%s\nDB_PASSWORD=%s\nJWT_SECRET=%s\nOPERATOR_PASSWORD=%s\nPGHOST=127.0.0.1\nPGPORT=%s\nPGDATABASE=naeil\nPGUSER=naeil\nPGPASSWORD=%s\n' \
        "$port" "$pw" "$(openssl rand -hex 32)" "$(openssl rand -hex 12)" "$port" "$pw" > .env.test)
    fi
    compose up -d --build --wait --wait-timeout 600
    # backend가 Flyway로 스키마를 만든 뒤여야 하므로 헬스체크 통과 뒤에 넣는다. 여러 번 실행해도 같은 결과다.
    operator_hash="$(PASSWORD="$(envval OPERATOR_PASSWORD)" python3 -I scripts/spring_scrypt.py)"
    compose exec -T db psql -v ON_ERROR_STOP=1 -q -U naeil -d naeil -v operator_hash="$operator_hash" < test-data/seed.sql
    echo "backend http://localhost:8080  ai http://localhost:8000  db 127.0.0.1:$(envval DB_PORT)"
    ;;
  down)
    compose down -v
    ;;
  *)
    echo "사용법: $0 up|down" >&2
    exit 2
    ;;
esac
