# Buyer Agent SaaS
조건 수집 → 상품·판매처 검색 → RAG 분석을 하는 AI 쇼핑 에이전트 (석사 논문 Buyer Agent의 서비스화).

## 구조
- `backend/` — LangGraph + FastAPI (지도: `backend/CLAUDE.md`, 작업 기록: `backend/TODO.md`, 테스트: `backend/tests`)
- `frontend/` — Next.js (하네스 게이트 대상 아님)
- `experiments/` — 실험 스크립트·결과
- `docs/specs/` — 기능 SPEC

## 규칙
- 브랜치 `agent/<이슈번호>-<요약>`, 커밋 `feat|fix|refactor|test|docs|chore: 설명`
- 하네스 규칙(작업 흐름·게이트·금지 사항)은 `.claude/CLAUDE.md`
