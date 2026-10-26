#!/usr/bin/env bash
# 트윈 서비스 배포 헬퍼 (로컬 → 서버 rsync + 원격 기동)
# 사용: ./deploy/deploy.sh [--web]
set -euo pipefail

# 공개판: 배포 대상은 직접 지정한다
SERVER="${TWIN_DEPLOY_SERVER:?TWIN_DEPLOY_SERVER=계정@서버 를 지정하십시오}"
PORT="${TWIN_DEPLOY_SSH_PORT:-22}"
REMOTE_DIR="${TWIN_DEPLOY_DIR:-~/twin}"
# pulse 프로파일 상시 포함 — SOUP-18 Pulse 채택(pulse-forecast). PULSE_ENABLED=false면 컨테이너는
# 떠도 트윈은 503(무영향). 프로파일 누락 시 재배포가 pulse-poc를 갱신 안 하는 풋건 방지.
PROFILE="--profile pulse"
[ "${1:-}" = "--web" ] && PROFILE="--profile web --profile pulse"

echo "▶ 코드 동기화 → $SERVER:$REMOTE_DIR"
# --delete: git서 삭제된 파일이 원격에 stale 잔존하지 않도록 소스 미러(예: 과거 삭제 테스트/모듈이
# VM에 남아 컨테이너 pytest 오탐·이미지에 죽은코드 유입). 플레인 --delete는 --exclude 대상은 보존.
# ⚠️ ~/twin은 순수 소스가 아님 — 런타임 데이터 포함. 반드시 보존(삭제 금지):
#   --exclude data : synthea 합성 데이터+JAR(git 부재·synthea 라우터가 /app/data/synthea 런타임 읽음)
#   --exclude '.env*' : .env 및 수동 백업(.env.bak.*)
rsync -avz --delete -e "ssh -p $PORT" \
  --exclude node_modules --exclude .git --exclude .next \
  --exclude __pycache__ --exclude '.env*' --exclude data \
  --exclude .venv --exclude venv --exclude .ruff_cache --exclude .pytest_cache \
  --exclude .bkit --exclude .claude --exclude '*.egg-info' \
  ./ "$SERVER:$REMOTE_DIR/"

echo "▶ 원격 빌드/기동"
# shellcheck disable=SC2029
ssh -p "$PORT" "$SERVER" "cd $REMOTE_DIR && \
  if [ ! -f .env ]; then echo '⚠ .env 없음 — .env.example 복사 후 값 입력 필요'; cp .env.example .env; fi && \
  docker compose $PROFILE up -d --build && docker compose ps"

echo "✔ 완료. 검증: ssh -p $PORT $SERVER 'curl -s http://127.0.0.1:8200/health/deps | python3 -m json.tool'"
