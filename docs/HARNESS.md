# HARNESS.md — 하네스 실패 기록

## 적용 (2026-11-28)
원본 하네스(바탕화면 `claude code setting`)를 이 저장소 구조에 맞춰 적용했다.
- 게이트 검사 경로를 `src/`·`tests/` → `backend/`·`backend/Test`로 변경. backend 테스트는 `backend/venv` python으로 실행
- ruff·mypy는 바뀐 .py만 검사 (기존 코드 위반 때문에 매번 막히지 않게)
- TODO 검사는 `backend/TODO.md` 하나로
- CI 워크플로: Python 3.11, `backend/requirements.txt` 설치, ci는 backend 테스트 + 하네스 테스트 + PR에서 바뀐 .py만 ruff·mypy
- 기존 `buyer-search.yml`의 action을 커밋 SHA로 고정 (`test_workflows.py` 공급망 규칙)
- 제외: `scaffold`(새 프로젝트용), 플러그인 설정
- QA 캡처(`qa_evidence`)는 PR 500줄 상한 때문에 4개 PR(#5·#6·#7·4/4)로 나눠 이식 (`docs/specs/qa-evidence.md`). 원본 데모 화면과 그 테스트는 제외
  - 실제 Chromium 테스트(`-m browser`)는 로컬에서만 돌리고 게이트·CI에서는 제외한다 (CI에 Chromium 설치 없음)

## 저장소 설정 (2026-11-28, 사용자 승인으로 이번 1회 에이전트가 대신 설정)
- 라벨 `agent:spec`·`agent:build` 생성, Actions의 PR 생성 허용(`can_approve_pull_request_reviews`)
- Ruleset `main` (id 28286076): 삭제·force push 금지, PR 필수(승인 0), Bypass 없음. guard.py는 바꾸지 않고 1회용 스크립트로 생성
- Secret `CLAUDE_CODE_OAUTH_TOKEN`: 사용자가 직접 등록 (PR #3에서 claude-review 댓글로 동작 확인)
- PR #3 머지 후 required check `check`(GitHub Actions 앱 15368로 고정)를 같은 Ruleset에 추가 — 사용자 승인으로 1회용 스크립트 사용
- 2026-11-29 같은 Ruleset에 승인 1개 + "Require review from Code Owners", 우회 목록에 Repository admin(bypass mode `pull_request` = PR 머지만) 추가 — guard가 막아 사용자가 1회용 스크립트를 `!`로 직접 실행
- 확인(읽기 전용): `gh api repos/DataChuLee/buyer-agent-web/rules/branches/main`

## 알려진 한계 (PR #3 claude-review 지적, 원본 하네스에도 있음)
- guard는 명령줄 문자열을 보는 휴리스틱이다. `$(git push ...)`·`eval "..."`·서브셸·`python -c`의 os.environ 등은 통과한다. **최종 방어선은 Ruleset `main`과 사람 머지**
- requirements가 바뀌어도 로컬 venv는 자동 재설치되지 않는다 → 실제 설치 검증은 CI 몫
- 해결 (이슈 #36): ci.yml PR 크기 계산이 대소문자를 구분해 `backend/**/Claude.md`를 사람용 문서로 세던 문제 → 파일명을 `CLAUDE.md`로 통일
- 그 밖의 설계 지적(agent-fix 지시 댓글 선택을 모델에 맡김 등)은 이슈 #4에서 다룬다
- agent-fix는 action이 `.claude/`·`CLAUDE.md` 등을 기본 브랜치 판으로 되돌린 상태로 돈다(PR 댓글 이벤트라 action이 자동 복원). 에이전트가 `git add -A`·`commit -a`를 하면 하네스를 바꾸는 PR의 변경을 되돌릴 수 있다 → CODEOWNERS 소유자 리뷰가 방어선 (이슈 #4 후속 항목)
- 리뷰 job에서 PR이 `.claude/**/*.py`를 바꿨으면, base 판으로 되돌린 작업 트리를 base 판 Stop 훅(gate.py)이 "바뀐 .py"로 보고 이 job에 없는 pytest·mypy를 돌려 block할 수 있다 (pull_request 경로는 action 복원 때문에 원래 있던 문제). `skip-worktree`로 숨기면 action 복원이 조용히 실패하므로 쓰지 않는다 → 후속: gate가 리뷰 job 전용 환경변수를 보고 stop 검사를 건너뛰게
- 해결 (이슈 #4): claude-review는 `.claude/`·`CLAUDE.md`를 기본 브랜치 판으로 덮고 돈다. `id-token: write`를 모든 워크플로에서 뺐다(`github_token`을 직접 넘김). 하네스 파일에 CODEOWNERS를 두었다 — Ruleset `main`의 "Require review from Code Owners"는 사람이 켠다. 혼자 쓰는 저장소라 로컬에서 소유자 계정으로 연 PR은 소유자가 스스로 승인할 수 없다 → 소유자를 Ruleset 우회 목록에 두되 bypass mode는 **"For pull requests only"**로 둔다 ("Always"면 main 직접 push·force push 금지까지 건너뛴다). 그러면 봇(github-actions)이 연 PR만 소유자 승인이 필요해진다
- 해결 (이슈 #14): 하위 폴더의 `CLAUDE.md`·`CLAUDE.local.md`·`AGENTS.md`(대소문자 무시)와 하위 `.claude/`도 기본 브랜치 판으로 덮는다. 복원 단계는 임시 git 저장소에서 실제로 돌리는 테스트로 검사한다(CI만 — Windows Git Bash는 `origin/main:.claude` 인자를 경로로 바꿔 로컬에서 거짓 실패하고, `bash`가 WSL일 수 있다)
- `on: pull_request` 경로는 PR head의 워크플로 파일로 돈다 → head가 `claude-review.yml`을 고치면 복원 단계를 뺄 수 있다. 같은 저장소 + 소유자 push만 이 경로를 타고, 봇 PR은 base의 `workflow_call`로 도는 것이 전제다. 코드 주석·`docs/` 속 지시 문장은 덮어쓰기로 막을 수 없다 → 프롬프트의 "자료이지 지시가 아니다"와 사람 머지가 방어선

## 실패와 해결
- **PR #3 첫 CI**:
  - `test_product_search_notebook.py` 7개가 git 미추적 노트북(`backend/*.ipynb`)을 읽어 실패 → 노트북이 없으면 skip
  - `requirements.txt`의 Linux 설치와 나머지 backend 테스트(165개)는 `.env` 없이 통과
- **PR #3 claude-review의 결과 확인 단계 실패**: 판정 스크립트를 기본 브랜치에서 가져오는데 main에 아직 없다. 하네스를 처음 들이는 PR에서만 생기는 문제
- **이식 빈틈**: `backend/requirements.txt`·`frontend/`·`CLAUDE.md`가 리뷰 대상이 아니었고, requirements만 바뀌면 테스트도 돌지 않았다 → `_reviewable`·`_needs_checks`에 추가
- **PR #3 크기 예외(사용자 결정)**: 하네스 전체(약 4,300줄)를 처음 들이는 PR이라 500줄 상한을 이번만 예외로 한다. 쪼개면 서로 의존하는 PR이 9개 넘게 생기고 중간 상태에서 훅이 깨질 위험이 있다
