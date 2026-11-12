#!/usr/bin/env bash
# QA 테스트 환경을 띄우고 내린다(ROC-72). 설명은 docs/test-env.md.
#   scripts/test-env.sh up     서비스 빌드·기동(헬스체크 통과까지 대기) + 테스트 데이터 적재
#   scripts/test-env.sh down   컨테이너와 DB 데이터를 모두 지움
# 소스 위치는 SRC_DIR(기본 ..)의 frontend·backend·ai·infra다. DB 비밀번호·JWT 서명 키·운영자 비밀번호는 이 임시 환경 전용 더미 기본값을 쓴다
# (docker-compose.test.yml, api-tests/support.py와 같은 값). 바꾸려면 DB_PASSWORD·JWT_SECRET·OPERATOR_PASSWORD 환경변수를 지정한다.
set -euo pipefail
cd "$(dirname "$0")/.."

# Dockerfile이 빌드 컨텍스트 밖(infra)에 있어서, 최신 compose(bake 빌더)가 "추가 권한 요청"으로 빌드를 막는다. 우리가 정한 경로만 쓰므로 허용한다.
export BUILDX_BAKE_ENTITLEMENTS_FS=0

compose() { docker compose -f docker-compose.test.yml "$@"; }

case "${1:-}" in
  up)
    # backend·frontend가 나눠 쓰는 이미지 폴더(docker-compose.test.yml). backend 컨테이너 사용자가 쓸 수 있게 열어 둔다.
    mkdir -p .local-storage/product-images && chmod -R 777 .local-storage
    compose up -d --build --wait --wait-timeout 600
    # backend가 Flyway로 스키마를 만든 뒤여야 하므로 헬스체크 통과 뒤에 넣는다. 여러 번 실행해도 같은 결과다.
    operator_hash="$(PASSWORD="${OPERATOR_PASSWORD:-qa-test-only-operator-pw}" python3 -I scripts/spring_scrypt.py)"
    compose exec -T db psql -v ON_ERROR_STOP=1 -q -U naeil -d naeil -v operator_hash="$operator_hash" < test-data/seed.sql
    # 시드 상품 A·B의 대표 이미지 파일(seed.sql의 storageKey). 없으면 상품 상세가 대표 이미지 대신 빈 자리를 보인다(TC-SHOP-005).
    # 1×1 PNG를 .jpg 이름으로 둔다. 브라우저는 내용으로 형식을 판단해 그대로 그린다.
    for key in qa-sample-a qa-sample-b; do
      base64 -d <<< 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==' > ".local-storage/product-images/$key.jpg"
    done
    echo "frontend http://localhost:${FRONTEND_PORT:-3000}  backend http://localhost:8080  ai http://localhost:8000  db 127.0.0.1:${DB_PORT:-5432}"
    ;;
  down)
    compose down -v
    rm -rf .local-storage
    ;;
  *)
    echo "사용법: $0 up|down" >&2
    exit 2
    ;;
esac
