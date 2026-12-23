# Buyer Agent

석사 학위 논문에서 제안한 **Buyer Agent**를 실제 웹 서비스로 옮기고, 측정하며 개선한 프로젝트입니다.

사용자가 자연어로 원하는 축구화 조건을 말하면, Buyer Agent가 조건 추출, 후속 질문, 상품 추천, 판매처 탐색, 상품 비교 분석까지 이어서 처리합니다. 한 번 답하고 끝나는 챗봇이 아니라, 현재 대화 상태와 사용자 조건을 보고 다음 작업을 스스로 정하는 구매 에이전트입니다.

**핵심 결과** (개선 전 코드와 같은 질문·조건으로 재측정, 상세는 [Evaluation](#evaluation))

- 라우팅 정답률 66.7% → **96.7%** (처음 보는 질문 기준 90.0%)
- 상품 분석 응답 p50 73.2초 → **4.9초**, 검색 p50 1,364ms → **233ms**
- 답변당 근거 없는 주장 2.56 → **0.23개**, 평가 과정에서 찾은 서비스 버그 8건 수정 및 회귀 테스트로 고정

## Demo

https://github.com/user-attachments/assets/68ed86c8-f8c9-4a0a-825c-842ac4a33fc2

- 핵심 흐름: 사용자 조건 입력 -> Agent 분석 -> 상품/판매처 추천 -> 비교 분석

## Why I Built This

석사 논문 **「A Buyer Agent for AI Commerce: General-Purpose vs Domain-Function Specific AI Agent」**(경희대학교 빅데이터응용학과, 2026)에서 출발했습니다.

### 문제: 지금의 AI 쇼핑 도구는 구매를 끝까지 도와주지 못합니다

- **플랫폼 AI 쇼핑 어시스턴트**(Amazon Rufus, 롯데ON 샬롯 등)는 자기 플랫폼 데이터만 봅니다. 여러 판매처의 가격과 조건을 비교해 주지 못합니다.
- **범용 AI 에이전트**(ChatGPT Agent 등)는 플랫폼 제약은 없지만, 가격대·지면·연령대 같은 세부 구매 조건을 정확히 반영하지 못합니다. 결국 사용자가 결과를 다시 검색해야 합니다.

### 접근: 한 도메인의 구매 과정에 특화된 에이전트

Buyer Agent를 제안했습니다. 이 에이전트는 여러 판매처를 아우르면서 구매 조건은 메타데이터로 정확히 걸러내고 사용자의 선호는 기억합니다. 축구화는 브랜드·가격대·지면·연령대를 동시에 따져야 하고 판매처 간 비교도 필요한 제품군이라 검증 도메인으로 골랐습니다.

### 논문 결과와 남은 한계

- 같은 축구화 구매 질문으로 ChatGPT Agent와 비교해 **답변 속도 3.38배**(평균 201초 vs 680초), **조건 정확도 96.83% vs 88.89%** 를 보였습니다.
- 하지만 평균 응답이 약 200초로 실제 서비스에 쓰기엔 느렸고, 단계가 순차로 실행되며 지연이 쌓였습니다.

### 이 저장소에서 한 것

논문의 프로토타입을 웹 서비스(Next.js + FastAPI, SSE 스트리밍)로 옮기고, 남은 한계를 하나씩 측정하며 고쳤습니다.

- 논문에서 쓴 Self-Query RAG는 측정해 보니 느리고 결과 0건이 잦아, 조건을 메타데이터 필터로 바로 거는 방식으로 바꿨습니다(Evaluation ①).
- 크롤 결과 캐시와 장애 판매처 실패 캐시로 응답 지연을 줄였습니다(③).
- 한 메시지에 여러 요청이 섞이면 하나만 처리하던 라우팅을, 매 단계 다시 판단하는 supervisor 구조로 바꿨습니다(④).

개선 전후 수치는 [Evaluation](#evaluation)에 있습니다. 논문 실험과는 질문과 측정 조건이 달라 두 결과의 숫자를 직접 비교하지는 않습니다.

## Key Contributions

- `LangGraph` 기반 Buyer Agent 설계: 상품 추천·판매처 탐색·상품 분석 중 다음 작업을 supervisor가 매 단계 다시 판단
- `FastAPI + Next.js` 구조에서 Agent 진행 상태와 결과를 `SSE`로 실시간 스트리밍
- 크롤링한 상품 데이터를 분석 흐름에 잇는 Agentic RAG 파이프라인(`crawl_and_index -> Chroma -> rag_search`)
- 사용자 조건 추출, 후속 질문 생성, 사용자 메모리 저장으로 입력이 불완전해도 이어지는 상담형 구매 흐름
- 개선 전 코드와 같은 질문·조건으로 다시 재는 평가 체계(`experiments/`)를 만들고, 그 과정에서 서비스 버그 8건을 찾아 수정

## Architecture

### System

```mermaid
flowchart TB
    subgraph Client["클라이언트 · Next.js"]
        UI["대시보드 · 채팅 UI"]
        Route["API Route"]
    end

    subgraph Server["백엔드 · FastAPI"]
        Stream["SSE 엔드포인트<br/>POST /chat/stream"]
        Agent["Buyer Agent · LangGraph<br/>Supervisor + 워커 3개"]
    end

    subgraph External["외부 소스"]
        Tavily["Tavily 검색<br/>상품·판매처 후보"]
        Sellers["판매처 사이트 4곳<br/>크롤링"]
    end

    subgraph Data["데이터"]
        PG[("Supabase Postgres<br/>대화 상태 · 사용자 메모리")]
        Chroma[("ChromaDB<br/>상품 문서")]
        Cache[("크롤 캐시")]
    end

    Auth["Supabase Auth"]

    UI --> Route
    UI --> Auth
    Route <-->|SSE| Stream
    Stream --> Agent
    Agent --> Tavily
    Agent --> Sellers
    Agent --> PG
    Agent --> Chroma
    Agent --> Cache

    classDef key stroke:#f08c00,stroke-width:3px
    class Agent key
```

프론트는 에이전트 내부 흐름을 모른 채 API route만 바라봅니다. 대화 상태(체크포인트)와 사용자 메모리는 Postgres에 저장합니다.

### Buyer Agent Flow

"나이키 10만원대 FG 축구화 추천해주고, 판매처 찾아서 비교해줘"라는 한 문장이 처리되는 과정입니다.

```mermaid
sequenceDiagram
    autonumber
    actor U as 사용자
    participant G as 조건 확인
    participant S as Supervisor
    participant P as 상품 탐색
    participant L as 판매처 탐색
    participant A as 상품 분석

    U->>G: 나이키 10만원대 FG 축구화 추천해주고, 판매처 찾아서 비교해줘
    G->>G: 조건 추출 · 필수 조건(브랜드·예산·지면) 검사
    opt 필수 조건 부족
        G-->>U: 후속 질문 (예: 선호 브랜드가 있나요?)
    end
    G->>S: 요청 기능 3개 전달

    S->>P: 1단계 실행
    P-->>U: 상품 후보 카드 (선택 대기)
    U->>P: 두 번째 걸로
    P->>S: 선택한 시리즈
    Note over S: 남은 단계를 다시 판단<br/>상품이 정해지기 전엔 판매처·분석을 실행하지 않음

    S->>L: 2단계 실행
    L-->>U: 판매처 후보 카드 (선택 대기)
    U->>L: 크레이지11
    L->>S: 선택한 판매처

    S->>A: 3단계 실행
    A->>A: 크롤링 → 검색 → 답변 생성 → 가격·URL 검사
    A-->>U: 비교 분석 + 상품 카드
```

- supervisor는 워커가 끝날 때마다 남은 단계를 다시 판단합니다(한 턴 최대 3단계). 상품이 정해지지 않았는데 판매처나 분석이 먼저 선택되면 코드로 순서를 바로잡습니다.
- 워커는 후보가 나오면 LangGraph `interrupt`로 멈추고 사용자의 선택을 기다립니다. "두 번째 걸로" 같은 선택뿐 아니라 "다른 거 보여줘", 조건 변경, 질문도 자연어로 처리합니다.
- "모두 비교해줘"처럼 판매처를 고를 필요가 없는 요청은 선택 단계를 건너뜁니다.

## Core Design

### 1. Stateful Agent Workflow

현재 의도, 누적 조건, 이전 검색 결과, 사용자 메모리를 그래프 상태로 함께 다룹니다.

추천, 판매처 탐색, 비교 분석은 책임이 서로 다릅니다. 셋을 한 번의 모델 호출에 밀어 넣으면 디버깅과 확장이 어려워서 상태 그래프 기반으로 각 단계를 분리했습니다.

### 2. Incomplete Input Handling

사용자는 처음부터 모든 조건을 입력하지 않습니다. 메시지에서 조건을 구조화해 추출하고 부족한 슬롯은 다시 질문하는 흐름을 넣었습니다. 검색창보다 상담형 인터페이스에 가까운 UX가 목표였습니다.

- 예산, 브랜드, 지면, 포지션, 연령대, 상품명, 판매처 추출
- 부족한 필드는 질문 시퀀스로 보완
- 후속 답변은 기존 조건과 병합
- 조건이 충분해지면 supervisor로 이동

### 3. Streaming-first UX

Next.js API route가 FastAPI `/chat/stream`에 연결되고 백엔드는 SSE로 진행 상태와 최종 결과를 순차적으로 반환합니다. 그래서 프론트는 완성된 결과를 한 번에 받지 않습니다.

- 현재 어떤 단계가 실행 중인지
- 응답이 스트리밍 중인지
- 최종 결과에 어떤 카드 데이터가 붙는지

검색, 크롤링, 분석이 함께 걸리는 구매 탐색 작업이라 최종 답변과 함께 진행 상태도 보여주도록 했습니다.

## RAG Pipeline

상품 비교 분석은 `crawl_and_index`와 `rag_search`를 묶은 파이프라인 위에서 동작합니다.

```mermaid
flowchart LR
    subgraph Collect["① 수집"]
        C1["판매처 크롤링<br/>24시간 캐시 · 장애 판매처 10분 건너뜀"]
        C2["정규화 후<br/>Chroma 적재"]
    end

    subgraph Retrieve["② 검색"]
        R1["메타데이터 필터<br/>판매처 · 가격 · 지면 · 모델"]
        R2["비축구화 제외"]
    end

    subgraph Generate["③ 생성 · 검증"]
        G1["비교 답변 생성"]
        G2{"가격·URL이<br/>문서와 일치?"}
    end

    OUT["답변 + 분석 카드"]

    C1 --> C2 --> R1 --> R2 --> G1 --> G2
    G2 -->|아니오 · 1회 재생성| G1
    G2 -->|예| OUT
    R2 -.->|문서 메타데이터로 카드 생성| OUT

    classDef key stroke:#f08c00,stroke-width:3px
    class G2 key
```

- 크롤링과 검색을 분리하고 같은 요청은 24시간 크롤 캐시·장애 판매처는 10분 실패 캐시로 건너뜀
- 상품 데이터를 `Document + metadata` 형태로 적재
- 앞 단계에서 확정한 판매처·가격·지면·모델 조건을 LLM 없이 Chroma 메타데이터 필터로 바로 적용
- 답변 생성 프롬프트는 `backend/app/rag/prompts/`에 버전과 변경 근거를 남겨 관리하고 답변의 가격·URL은 코드로 문서와 대조(실패 시 1회 재생성)
- 프론트에서 바로 쓸 분석 카드 데이터를 최종 텍스트 응답과 따로 생성

## Evaluation

개선 전후를 **같은 질문·같은 모델·같은 조건**으로 다시 측정했습니다. 막대는 측정값, 선은 95% 신뢰구간입니다.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/experiments-dark.svg">
  <img alt="실험별 기준선과 개선 후 비교 차트(95% 신뢰구간 포함)" src="docs/images/experiments-light.svg">
</picture>

| # | 바꾼 것 | 결과 | 표본 |
|---|---|---|---|
| ① | 검색 필터: LLM이 매번 만들던 필터(SelfQuery) → 메타데이터 직접 필터 | 검색 p50 1,364ms → **233ms**, 결과 0개 17/90 → **0/90** | 30문항 × 3회 |
| ② | LLM 채점(CRAG·Self-RAG) 검증 → 효과 없음(p=1.0) 확인, 원인인 생성 프롬프트 한 줄 수정 + 결정적 검사로 교체 | 답변당 근거 없는 주장 2.56 → **0.23개**, LLM 호출 3 → 1회 | 30문항 × 2회 |
| ③ | 크롤 캐시 재측정 + 판매처 장애용 실패 캐시 | 응답 p50 73.2초 → **4.9초**, 장애 중 28.6초 → **5.5초** | 24쌍 / 장애 주입 |
| ④ | 라우팅: 단일 의도 → 다중 기능 + 조건 게이트 | 정답률 66.7% → **96.7%** (p=0.0001) | 60문항 × 3회 |
| ⑤ | 같은 프롬프트·규칙의 단일 ReAct 에이전트와 비교 | 현재 구조 **96.1%** vs 단일 에이전트 82.2% (p=0.0117) | 60문항 × 3회 |

<details>
<summary><b>평가 방법</b></summary>

개선 전 코드는 git 기록에서 복원하거나 해당 단계만 끈 상태로 같은 조건에서 실행했습니다. 가격·링크·조건 만족은 코드로 대조했고, 근거 없는 주장은 생성 모델과 다른 모델(gpt-4o)이 어느 방식의 답변인지 모르는 상태로 판정한 뒤 표본을 사람이 검수했습니다. 비교는 질문 단위 짝 검정입니다.

</details>

<details>
<summary><b>평가로 찾은 버그 8건</b></summary>

- 문서에 없는 기능 설명을 요구하던 생성 프롬프트
- 정상 문서를 지우던 CRAG
- "10만원대" 오해로 생긴 거짓 "결과 없음"
- 신가드·축구공에 밀려 축구화가 0건이 되던 검색
- 장애 중 매 요청 타임아웃 대기
- HG·"퓨처" 조건 누락
- 분석을 상품 탐색보다 먼저 실행하던 supervisor
- "TF용"처럼 한글이 붙은 지면을 놓치던 분석 에이전트

모두 회귀 테스트로 고정했습니다.

</details>

<details>
<summary><b>처음 보는 질문으로 한 과적합 확인</b></summary>

평가셋과 겹치지 않는 질문(분석 30·라우팅 30)으로 다시 쟀습니다. 분석은 같은 수준(근거 없는 주장 0.28개)이 나왔고 새 버그 1건을 더 찾았습니다. 라우팅은 90.0%로 평가셋(96.7%)보다 낮았고, 단일 에이전트와의 차이도 92.2% vs 87.8%로 줄어(p=0.5) ⑤의 결론은 "다중 기능 요청(100% vs 72%)과 필수 조건 규칙에서 낫다"로 좁혀 말합니다.

</details>

<details>
<summary><b>평가의 한계</b></summary>

질문은 직접 작성(검색·분석은 실제 DB 조합에서 규칙 생성)했고, 판정자 LLM의 오판이 있어 ②의 최종값은 상한입니다. 실패 캐시는 실측 타임아웃을 주입한 측정입니다.

</details>

상세 결과는 [`experiments/결과_정리.md`](experiments/결과_정리.md)에 정리했습니다.

## Tech Stack

| 영역 | 기술 |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS, Framer Motion |
| Backend | Python, FastAPI, LangGraph, LangChain, OpenAI API |
| Data / RAG | ChromaDB, 판매처 크롤러 |
| Infra | Supabase (Auth), SSE, Docker |

본문 폰트는 [Pretendard](https://github.com/orioncactus/pretendard)(SIL Open Font License 1.1)를 사용합니다. 라이선스 전문은 `frontend/app/fonts/Pretendard-LICENSE.txt`에 있습니다.

## Getting Started

```bash
# frontend
cd frontend
npm install
npm run dev

# backend
cd backend
pip install -r requirements.txt
uvicorn app.api.main:app --reload --port 8000
```

주요 환경 변수는 다음과 같습니다.

```env
OPENAI_API_KEY=
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=
NEXT_PUBLIC_BACKEND_URL=http://127.0.0.1:8000

# backend: 로그인 토큰 검증 (없으면 채팅 API가 503으로 거부)
SUPABASE_URL=
# 레거시 JWT secret(HS256)으로 서명하는 Supabase 프로젝트만
SUPABASE_JWT_SECRET=
```

테스트는 백엔드 기준으로 실행합니다.

```bash
cd backend
python -m unittest discover -s tests -t . -p "test_*.py"
```

조건 정규화, supervisor·워커 라우팅, 캐시, 크롤러 정규화, FastAPI 응답·진행 이벤트 등을 테스트로 확인합니다.

## What I Learned

- LLM 기능을 제품 흐름으로 만들려면 프롬프트보다 상태 설계가 더 중요했습니다.
- 후속 질문 흐름은 사용자가 조건을 완성해서 입력하지 않는다는 전제에서 출발해야 했습니다.
- 긴 Agent 작업에서는 최종 응답과 함께 진행 상태 스트리밍도 UX에 크게 영향을 줬습니다.
- RAG에서는 답변 품질과 함께 프론트에서 바로 사용할 구조화 데이터를 만드는 방식도 정해야 했습니다.

## Limitations & Next Steps

- 크롤 단계 상품 분류 개선 필요(현재 비축구화를 상품명 키워드로 제외, 연령대·사이즈 메타데이터 오류 존재)
- 평가 질문 사람 검수와 실사용 로그 기반 평가(캐시 적중률, 가격 신선도)
- 실패 캐시를 워커 간 공유 저장소로 이동(현재 프로세스 메모리)
