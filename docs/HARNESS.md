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
- 확인(읽기 전용): `gh api repos/DataChuLee/buyer-agent-web/rules/branches/main`

## 알려진 한계 (PR #3 claude-review 지적, 원본 하네스에도 있음)
- guard는 명령줄 문자열을 보는 휴리스틱이다. `$(git push ...)`·`eval "..."`·서브셸·`python -c`의 os.environ 등은 통과한다. **최종 방어선은 Ruleset `main`과 사람 머지**
- requirements가 바뀌어도 로컬 venv는 자동 재설치되지 않는다 → 실제 설치 검증은 CI 몫
- ci.yml PR 크기 계산의 `endswith("CLAUDE.md")`가 대소문자를 구분해 `backend/**/Claude.md`를 사람용 문서로 센다 (후속 이슈)
- 그 밖의 설계 지적(agent-fix 지시 댓글 선택을 모델에 맡김, 리뷰 시 PR head의 `.claude/` 설정 사용, `id-token: write`, CODEOWNERS 없음 등)은 후속 이슈로 분리

## 실패와 해결
- **PR #3 첫 CI**:
  - `test_product_search_notebook.py` 7개가 git 미추적 노트북(`backend/*.ipynb`)을 읽어 실패 → 노트북이 없으면 skip
  - `requirements.txt`의 Linux 설치와 나머지 backend 테스트(165개)는 `.env` 없이 통과
- **PR #3 claude-review의 결과 확인 단계 실패**: 판정 스크립트를 기본 브랜치에서 가져오는데 main에 아직 없다. 하네스를 처음 들이는 PR에서만 생기는 문제
- **이식 빈틈**: `backend/requirements.txt`·`frontend/`·`CLAUDE.md`가 리뷰 대상이 아니었고, requirements만 바뀌면 테스트도 돌지 않았다 → `_reviewable`·`_needs_checks`에 추가
- **PR #3 크기 예외(사용자 결정)**: 하네스 전체(약 4,300줄)를 처음 들이는 PR이라 500줄 상한을 이번만 예외로 한다. 쪼개면 서로 의존하는 PR이 9개 넘게 생기고 중간 상태에서 훅이 깨질 위험이 있다
