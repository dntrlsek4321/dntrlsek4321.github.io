#!/usr/bin/env bash
# 빌드 + 커밋 + 푸시를 한 번에. 사용법: ./publish.sh "커밋 메시지"
set -euo pipefail
cd "$(dirname "$0")"

python3 build.py

msg="${1:-post: 블로그 업데이트 $(TZ=Asia/Seoul date '+%Y-%m-%d %H:%M')}"

git add -A
if git diff --cached --quiet; then
  echo "변경 사항이 없어 커밋을 건너뜁니다."
  exit 0
fi

git commit -m "$msg"
git push origin main
echo "배포 완료: https://dntrlsek4321.github.io/"
