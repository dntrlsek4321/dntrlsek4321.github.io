#!/usr/bin/env bash
# 빌드 + 커밋 + 푸시를 한 번에. 사용법: bash publish.sh "커밋 메시지"
#
# 푸시 순서
#   ① git push origin main 그대로 (성공하면 예전과 동일하게 종료)
#   ② ①이 403/인증 거부로 실패하면 GitHub Git Data API 폴백
#      (`scripts/blog_push_git_data.py`, 금고 GITHUB_TOKEN 사용 · 토큰 값은 출력하지 않음)
#      ※ non-fast-forward·네트워크 오류처럼 403/인증 거부가 아니면 폴백하지 않는다.
#   생성물 HTML만 단독 변경된 폴백 푸시는 그 스크립트의 가드가 차단한다
#   (의도된 단독 푸시면 PUBLISH_ALLOW_GENERATED=1 bash publish.sh "메시지").
set -euo pipefail
cd "$(dirname "$0")"
REPO_DIR="$(pwd)"
GIT_DATA_PUSH="$REPO_DIR/../../scripts/blog_push_git_data.py"

python3 build.py

msg="${1:-post: 블로그 업데이트 $(TZ=Asia/Seoul date '+%Y-%m-%d %H:%M')}"

git add -A
if git diff --cached --quiet; then
  echo "변경 사항이 없어 커밋을 건너뜁니다."
  exit 0
fi

git commit -m "$msg"

# ── ① 기존 경로: 평소 git push ──
push_log="$(mktemp "${TMPDIR:-/tmp}/publish_push.XXXXXX")"
if git push origin main >"$push_log" 2>&1; then
  cat "$push_log" >&2
  rm -f "$push_log"
  echo "배포 완료: https://sleepspacelab.kr/"
  exit 0
fi
push_out="$(cat "$push_log")"
rm -f "$push_log"
printf '%s\n' "$push_out" >&2

# 403/인증 거부만 폴백 대상 (다른 push 오류는 원격 덮어쓰기 위험이 있어 폴백하지 않음)
is_push_auth_failure() {
  grep -Eqi 'returned error: 403|HTTP[^0-9]*403|Permission to .* denied|Authentication failed|could not read Username|terminal prompts disabled|Write access to repository not granted|Invalid username or token|Bad credentials|support for password authentication' <<<"$1"
}

if ! is_push_auth_failure "$push_out"; then
  echo "푸시 실패: git push 오류가 403/인증 문제가 아니라 Git Data API 폴백을 건너뜁니다. (로컬 커밋은 남아 있음)" >&2
  exit 1
fi

# ── ② 403/인증 거부 → GitHub Git Data API 폴백 ──
echo "[폴백] git push 403/인증 거부 → GitHub Git Data API(scripts/blog_push_git_data.py)로 푸시합니다." >&2

if [[ ! -f "$GIT_DATA_PUSH" ]]; then
  echo "푸시 실패: Git Data API 폴백 스크립트가 없습니다: $GIT_DATA_PUSH" >&2
  exit 1
fi
if [[ -z "${GITHUB_TOKEN:-}" ]]; then
  echo "푸시 실패: Git Data API 폴백에 필요한 GITHUB_TOKEN(금고 명명 비밀)이 없습니다. (로컬 커밋은 남아 있음)" >&2
  exit 1
fi

fallback_args=(--no-commit --repo "$REPO_DIR" -m "$msg")
if [[ "${PUBLISH_ALLOW_GENERATED:-0}" == "1" ]]; then
  fallback_args+=(--allow-generated)
fi

if GITHUB_TOKEN="$GITHUB_TOKEN" python3 "$GIT_DATA_PUSH" "${fallback_args[@]}"; then
  echo "배포 완료: https://sleepspacelab.kr/ (Git Data API 폴백)"
  exit 0
fi
echo "푸시 실패: Git Data API 폴백도 실패했습니다. (로컬 커밋은 남아 있음)" >&2
exit 1
