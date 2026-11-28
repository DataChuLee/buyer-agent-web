# HARNESS.md — 하네스 실패 기록

## 적용 (2026-11-28)
원본 하네스(바탕화면 `claude code setting`)를 이 저장소 구조에 맞춰 적용했다.
- 게이트 검사 경로를 `src/`·`tests/` → `backend/`·`backend/Test`로 변경. backend 테스트는 `backend/venv` python으로 실행
- ruff·mypy는 바뀐 .py만 검사 (기존 코드 위반 때문에 매번 막히지 않게)
- TODO 검사는 `backend/TODO.md` 하나로
- CI 워크플로: Python 3.11, `backend/requirements.txt` 설치, ci는 backend 테스트 + 하네스 테스트 + PR에서 바뀐 .py만 ruff·mypy
- 기존 `buyer-search.yml`의 action을 커밋 SHA로 고정 (`test_workflows.py` 공급망 규칙)
- 제외: `qa-evidence`(원본 `src/qa_evidence` 패키지 필요), `scaffold`(새 프로젝트용), 플러그인 설정

## 저장소 설정 (2026-11-28, 사용자 승인으로 이번 1회 에이전트가 대신 설정)
- 라벨 `agent:spec`·`agent:build` 생성, Actions의 PR 생성 허용(`can_approve_pull_request_reviews`)
- Ruleset `main` (id 28286076): 삭제·force push 금지, PR 필수(승인 0), Bypass 없음. guard.py는 바꾸지 않고 1회용 스크립트로 생성
- 남은 것(사람): Secret `CLAUDE_CODE_OAUTH_TOKEN`, 첫 CI 통과 후 required check `check` 추가
- 확인(읽기 전용): `gh api repos/DataChuLee/buyer-agent-web/rules/branches/main`

## 실패와 해결
- (없음)
