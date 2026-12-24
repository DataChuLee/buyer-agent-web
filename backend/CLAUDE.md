# 인터뷰 형식
- 작업을 수행하는 과정에서 모르거나 애매한 게 있으면 인터뷰 형식 (카드 형식)으로 질문해주세요.

---

# Buyer Agent SaaS - Backend

## Overview
LangGraph + FastAPI 기반 AI 쇼핑 에이전트. 사용자 조건 수집 → 상품/판매자 크롤링 → RAG 검색 → 분석 결과 반환.

## Entry Point
- 채팅 API: `uvicorn app.api.main:app --reload` (`backend/`에서 실행)
- 결제 자동화 워커(별도 프로그램): `uvicorn automation_worker.main:app`

## Tech Stack
- Agent: LangGraph (Supervisor + 워커, `interrupt()`로 사용자 선택 대기)
- LLM: OpenAI `gpt-4o-mini`, Supervisor는 `gpt-5.4-nano`, 임베딩은 `text-embedding-3-small`
- API: FastAPI + SSE 스트리밍, Supabase 로그인 검증
- Vector DB: ChromaDB (RAG)
- 상품 검색: Tavily · 크롤링: Playwright
- 대화·프로필 저장: Postgres(Supabase). `DATABASE_URL`이 없으면 서버가 시작되지 않는다 (로컬만 `ALLOW_IN_MEMORY_STATE=1`로 메모리 사용)

## Architecture

```mermaid
flowchart TD
    User([사용자]) -->|Bearer 토큰 + session_id, message| API["app/api<br/>POST /chat · /chat/stream"]
    API --> LM

    subgraph GRAPH["app/agent · LangGraph"]
        LM[load_user_memory] --> EX[extract_conditions_and_intent]
        EX --> CH[check_conditions]
        CH -->|조건 부족| ASK[ask_missing_node]
        CH -->|일반 대화| CC[chitchat_node]
        CH -->|상품 안내| PG[product_guide_node]
        CH -->|구매 준비| PP[purchase_prepare_node]
        CH -->|검색·분석| SV[supervisor_node]
        SV <--> PS[product_search_worker_node]
        SV <--> SS[seller_search_worker_node]
        SV <--> PA[product_analysis_worker_node]
        PA -->|상품 선택| PP
        SV -->|되묻기| E([END])
        SV -->|완료| SAVE[queue_user_memory_save]
        CC --> SAVE
        PG --> SAVE
    end

    PS -->|캐시 우선, 없으면 Tavily| CR[app/crawling<br/>크롤러 4곳 · 캐시]
    SS -->|캐시 우선, 없으면 Tavily| CR
    PA -->|실시간 크롤링·인덱싱| CR
    PA -->|검색·답변 생성| RAG[app/rag]
    PP --> CO[app/checkout<br/>결제 세션 생성]
    CR -->|저장| DB[(ChromaDB)]
    RAG -->|검색| DB
    GRAPH <-->|대화·프로필| PG2[(Postgres)]
```

## Folder Map
`app/agent`, `app/api`, `app/crawling`, `app/domain`, `app/rag`, `tests`에는 상세 `CLAUDE.md`가 있다.
- `app/` → 채팅 API 서버
  - `api/` → HTTP·SSE, 로그인 검증
  - `agent/` → 그래프(`graph.py`), 조건 추출(`condition_extraction.py`), 상태(`state.py`), 하위 에이전트, `orchestration/`
  - `rag/` → 벡터 저장소, 검색·답변 생성, `prompts/`
  - `crawling/` → 판매처별 크롤러(`sellers/`), 인덱싱, 캐시, 워밍업
  - `checkout/` → 결제 세션 생성
  - `domain/` → 상품·판매처·조건 규칙 (외부 호출 없음)
  - 폴더 사이의 의존 방향은 `tests/test_dependency_rules.py`가 검사한다 (허용 표는 `docs/specs/backend-structure.md`)
- `automation_worker/` → 결제 자동화. `app`과 서로 import하지 않는다
- `tests/` → 테스트 · `benchmarks/` → 성능 측정

폴더별 의존 방향은 `docs/specs/backend-structure.md`의 표를 따른다.

## Class-Based / OOP Structure
백엔드는 함수형 LangGraph 노드와 클래스 기반 컴포넌트를 함께 사용한다.
루트 문서에는 주요 책임만 요약하고, 상세 구현은 각 폴더/파일의 코드 기준으로 확인한다.

### 주요 클래스 영역
- `app/api/main.py`
  - `ChatRequest`, `ChatResponse` → API 입출력 Pydantic 모델
- `app/agent/state.py`
  - `BuyerAgentStateV2`, `SearchResultItem`, `UserProfile` → LangGraph 상태와 사용자 프로필 타입
- `app/agent/`
  - `ExtractedConditions`, `ExtractionResult`, `ParsedProducts`, `ParsedSellers` → LLM 구조화 출력 모델
- `app/checkout/checkout_adapter.py`
  - `CheckoutFlowDefinition` → 판매자별 결제 플로우 정의
  - `CheckoutAdapter` → 결제 세션 생성 기본 인터페이스
  - `Crazy11CheckoutAdapter` → 크레이지11 전용 결제 플로우 구현
- `automation_worker/`
  - `AutomationCommandRunner` → 브라우저 자동화 명령 실행 추상화
  - `AgentBrowserCommandRunner` → `agent-browser` 기반 실행기
  - `CheckoutAutomationDriver` → 결제 자동화 드라이버 인터페이스
  - `Crazy11AgentBrowserDriver` → 크레이지11 결제 자동화 구현
  - `LocalAutomationService` → 결제 준비/승인/완료 흐름 조율 서비스

### OOP 작성 규칙
- 공통 인터페이스/추상 클래스는 `ABC` 기반으로 정의한다.
- 판매자별 차이는 하위 클래스 또는 어댑터로 분리한다.
- API/Agent 계층은 직접 브라우저 자동화를 수행하지 않고 서비스/드라이버 계층을 호출한다.
- 루트 `CLAUDE.md`에는 전체 구조만 기록하고, 상세 변경은 관련 코드와 폴더 문서에 맞춰 관리한다.


## Conventions
- 한국어 주석 사용

## CLAUDE CODE 답변 규칙
- 한국어로 답변

## 자동 업데이트 규칙 (필수)
backend 코드나 구조를 바꿨으면 아래 문서를 업데이트할 것:

1. **`backend/TODO.md`** (폴더별 `TODO.md`는 만들지 않는다 — 게이트는 이 파일만 인정. 예전 폴더별 기록은 `docs/archive/`)
   - 작업한 내용 → `- [x]` 완료 항목으로 추가
   - 발견한 버그 / 남은 작업 → `- [ ]`로 추가

2. **해당 폴더의 `CLAUDE.md`**
   - 새로운 파일이 생겼거나 구조가 바뀌었을 때만 업데이트
   - 변경 없으면 그대로 둘 것
