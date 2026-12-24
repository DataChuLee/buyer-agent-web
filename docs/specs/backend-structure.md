# backend 폴더 구조 정리 SPEC
> 상태: 승인됨 (2026-12-23, 소유자가 채팅에서 질문 4개의 제안대로 승인. 안내 문서 이름 통일을 추가로 요청)
> 이슈: #36

backend의 폴더 이름과 위치가 실제 시스템 구조와 맞지 않아, 코드를 어디서 찾고 어디에 둘지 알기 어렵다. 이 요구사항 명세(SPEC)는 서비스 동작을 바꾸지 않고 backend를 계층 구조로 옮긴 뒤, 파일 안에 섞인 책임을 나눈다. **포맷 → 이동 → 리팩토링** 순서로 진행한다.

## 왜 (문제)
| 문제 | 영향 |
|---|---|
| 운영 크롤러 이름이 `*_test.py`다 | 테스트 코드로 오해한다 |
| `Tools/`에 도메인 규칙·RAG·크롤 인덱싱·결제 준비가 섞여 있다 | 새 코드를 둘 곳이 불분명하다 |
| 판매처·분석 에이전트와 워커가 상품 에이전트의 비공개 함수를 가져다 쓴다 | 상품 에이전트를 고치면 다른 기능이 깨질 수 있다 |
| 메인 그래프와 `orchestration/workers.py`가 서로 import한다 | 함수 안 지연 import로 피하고 있다 |
| 판매처 도메인 표가 두 파일에 따로 있다 | 판매처를 추가할 때 한쪽을 빠뜨릴 수 있다 |
| 별도 프로그램인 `AutomationWorker/`가 API 서버 폴더들과 섞여 있다 | 실행 단위가 드러나지 않는다 |

## 목표 구조
```
backend/
├─ app/                  채팅 API 서버
│  ├─ api/               HTTP·SSE, 로그인 검증
│  ├─ agent/             그래프, 상태, 하위 에이전트, orchestration/
│  ├─ rag/               벡터 저장소, 검색·답변 생성, prompts/
│  ├─ crawling/          판매처별 크롤러(sellers/), 인덱싱, 캐시, 워밍업
│  ├─ checkout/          결제 세션 생성
│  └─ domain/            상품·판매처·조건 규칙 (외부 호출 없음)
├─ automation_worker/    결제 자동화 (별도 실행)
├─ tests/
├─ benchmarks/           그대로
└─ Dockerfile · requirements.txt · warmup_keywords.yaml · TODO.md   그대로
```

허용하는 의존 방향 (같은 폴더 안은 자유):

| 폴더 | import할 수 있는 곳 |
|---|---|
| `api` | `agent`, `crawling`(워밍업만) |
| `agent` | `rag`, `crawling`, `checkout`, `domain` |
| `crawling` | `rag`(벡터 저장소만), `domain` |
| `rag`, `checkout` | `domain` |
| `domain` | 없음 |
| `automation_worker` | `app` 전체 금지 (반대 방향도 금지) |

## 무엇을 (요구사항)

### 안내 문서 이름 통일 (0단계보다 먼저)
- `backend/`와 `frontend/`의 `Claude.md`를 모두 `CLAUDE.md`로 바꾸고, 참조와 CODEOWNERS도 맞춘다. 내용은 바꾸지 않는다.
- 대소문자를 구분하는 환경(Linux, CI)에서도 Claude Code가 폴더별 안내 문서로 인식하게 하고, CI의 PR 크기 계산과도 맞춘다.

### 0단계. 준비
- 현재 backend·하네스 테스트의 통과·실패·제외 수를 기록해 이후 단계의 비교 기준으로 쓴다.
- `interrupt()`로 멈춘 대화를 저장했다가 재개하는 테스트가 충분한지 확인하고, 없으면 추가한다.
  - 코드상 체크포인트에는 dict·문자열·메시지만 저장되고 이 저장소의 클래스는 들어가지 않는 것으로 보인다. 실제 Supabase 데이터는 확인하지 않았다.
- 기준선(2026-12-23, Python 3.11, `9d660e1`의 backend 코드): backend 테스트 194개 통과, 7개 건너뜀. 건너뛴 7개는 git에 없는 노트북을 읽는 테스트다.
  - 하네스 테스트는 359개 통과(새 파일명 검사 1개 포함), `browser` 2개 제외.

### 1단계. 포맷·린트·타입
- 밀린 ruff와 mypy 위반만 고친다. 이름만 바뀐 `.py`도 CI 검사 대상이라 이동보다 먼저 한다.
- 측정값(2026-12-23, `9d660e1`): 포맷 변경 2,978줄, ruff 위반 76개, mypy 오류 35개(Agent 16, benchmarks 14, Tools 4, Crawling 1).
- 자동 수정이 import를 지울 때는 다른 파일이나 테스트의 `patch()`가 그 이름을 쓰는지 확인한다.

### 2단계. 이동
파일은 통째로 옮기고, 함수를 나누거나 로직을 고치지 않는다. 아래 경로는 `backend/` 기준이다.

| 지금 | 이동 후 |
|---|---|
| `FastAPI/{main,auth,loop_factory}.py` | `app/api/` 같은 이름 |
| `Agent/LangGraph_buyeragent_with_personalization.py` | `app/agent/graph.py` |
| `Agent/{product_search,seller_search,product_analysis}_agent.py`, `Agent/orchestration/` | `app/agent/` 같은 이름 |
| `State/AgentState_personalization.py` | `app/agent/state.py` |
| `Tools/rag_search.py` | `app/rag/rag_search.py` |
| `Tools/vectorstore_singleton.py` | `app/rag/vectorstore.py` |
| `prompts/` | `app/rag/prompts/` |
| `Tools/{crawl_and_index,crawl_registry,warmup_crawler}.py` | `app/crawling/` 같은 이름 |
| `Crawling/{crazy11,soccerboom,redsoccer,cafostore}_test.py` | `app/crawling/sellers/{crazy11,soccerboom,redsoccer,cafostore}.py` |
| `Crawling/seller_total_test.py` | `app/crawling/runner.py` |
| `Tools/checkout_adapter.py` | `app/checkout/checkout_adapter.py` |
| `Tools/{seller_normalization,seller_selection,condition_sanitization}.py` | `app/domain/` 같은 이름 |
| `AutomationWorker/` | `automation_worker/` |
| `Test/` | `tests/` |
| `Test/test.py`, `Crawling/crawler_result.csv` | 삭제 (코드에서 읽는 곳 없음) |

- 함께 고칠 곳: import와 `patch()` 문자열, 로거 이름을 확인하는 테스트, Dockerfile, `.gitignore`, `buyer-search.yml`·`ci.yml`, `gate.py`와 그 테스트, 하네스 스킬·에이전트 문서, `benchmarks/`, `experiments/`, 프론트 주석, README와 폴더 문서.
- 파일 위치로 경로를 계산하는 코드는 깊이가 바뀐다. `.chroma_store`, `crawl_registry.json`, `warmup_keywords.yaml`은 **지금과 같은 실제 경로**를 가리켜야 한다. 틀리면 오류 없이 빈 저장소로 시작할 수 있다.
- 실행 명령은 `uvicorn app.api.main:app`, 이벤트 루프 옵션은 `app.api.loop_factory:selector_loop_factory`로 바뀐다. 옛 경로용 호환 파일은 두지 않는다.
- 그래프 노드 이름과 `@task` 이름은 저장된 대화의 재개에 쓰이므로 바꾸지 않는다.
- 폴더별 `CLAUDE.md`를 새 폴더에 맞춰 옮기고, 실제 코드와 다른 설명을 고친다. 폴더별 `TODO.md`는 결정 4대로 모으고 보관한다.
- `experiments/`는 경로만 고치고, 그 때문에 검사 대상이 된 파일은 포맷·린트·타입도 맞춘다. 결과 파일과, 과거 커밋을 가리키는 `git show ...:backend/Agent/...` 표기는 그대로 둔다.

### 3단계. 리팩토링
- 상품 파싱·브랜드·가격 규칙을 `product_search_agent.py`에서 `app/domain/`으로 옮긴다. 다른 파일이 쓰는 함수는 공개 이름으로 바꾼다.
- 조건 추출을 `graph.py`에서 `app/agent/condition_extraction.py`로 나눠 순환 import를 없앤다.
- 판매처 도메인·표시 이름·별칭 표를 `app/domain/` 한 곳으로 모은다. 값이 서로 다르면 임의로 합치지 않고 기록한 뒤 확인받는다.
- `sys.path` 수정을 서비스 코드에서 없앤다. `try/except ImportError` 이중 import는 파일이 여러 폴더로 나뉘면 동작할 수 없어 2단계에서 먼저 없앴다.
- 의존 방향 검사 테스트를 추가한다. 지연 import도 검사한다.

## PR 나누기
각 PR은 500줄 상한을 지키고, 단독으로 머지해도 서비스가 동작해야 한다. 개수는 예상이며 실제 변경량에 따라 달라진다. 예외: 1단계의 `Agent`·`Test`·`benchmarks`, 2단계 전체, 3단계 전체는 소유자 결정(2026-12-23)으로 상한을 넘겨 각각 한 PR에 담는다.

| 단계 | 예상 PR | 나누는 기준 |
|---|---|---|
| 문서 이름 | 1개 | 이 SPEC과 `CLAUDE.md` 이름 통일 |
| 0 | 0~1개 | 재개 테스트를 추가할 때만 |
| 1 | 7개 이상 | 폴더별. 큰 파일(`workers.py`, `test_orchestration_workers.py`)은 단독 |
| 2 | 1개 | 전체 이동 (소유자 결정) |
| 3 | 1개 | 상품 규칙, 조건 추출, 판매처 표, import 정리와 의존 검사 (소유자 결정) |

## 인수조건
공통
- [x] 각 PR에서 backend·하네스 테스트, ruff, mypy가 통과하고, 삭제·제외한 테스트 때문에 통과 수가 줄지 않는다
- [x] `/health`, `/chat`, `/chat/stream`의 경로, 요청·응답 형식, SSE 이벤트 이름이 전과 같다

안내 문서 이름
- [x] git에 `Claude.md`라는 이름의 파일이 없고, 현재 안내 문서와 설정이 `CLAUDE.md`를 가리킨다 (파일명은 하네스 테스트, 참조 문구는 수동으로 확인)

1단계
- [x] backend 전체에서 `ruff check`, `ruff format --check`, `mypy` 위반이 0개다

2단계
- [x] `backend/`에서 `app.api.main`과 `automation_worker.main`을 import할 수 있다
- [ ] Docker 이미지가 빌드되고 컨테이너의 `/health`가 200을 반환한다
- [x] `CHROMA_PERSIST_DIR`가 없을 때 벡터 저장소와 크롤 기록이 모두 `backend/.chroma_store`를 가리킨다
- [x] 워밍업 설정과 답변 프롬프트를 새 위치의 코드가 읽는다
- [x] 멈춘 대화를 저장한 뒤 그래프를 새로 만들어도 이어서 재개된다
- [x] 노드 이름과 `@task` 이름이 이동 전과 같다
- [x] `backend/tests` 변경에 게이트가 backend 테스트를 실행하고, 테스트만 바뀌면 `TODO.md` 갱신을 요구하지 않는다
- [x] 코드·설정·현재 안내 문서에 옛 경로가 남아 있지 않다 (작업 기록, 기존 SPEC, 실험 결과, 과거 커밋 표기는 제외)
- [x] 폴더별 `TODO.md`가 없고, 남은 항목은 `backend/TODO.md`에, 완료 기록은 `docs/archive/`에 있다

3단계
- [x] 허용하지 않은 방향의 import가 있으면 의존 방향 테스트가 실패한다
- [x] `app/agent/`의 모듈들이 순환 import 없이 각각 단독으로 import된다
- [x] 하위 에이전트끼리 서로의 비공개 함수(`_`로 시작)를 import하지 않는다
- [x] 판매처 도메인 표가 한 곳에만 있다
- [x] 옮긴 함수의 기존 테스트가 기대값 변경 없이 통과한다

## 범위 밖
- `frontend/` 구조 변경과 `dashboard/page.tsx` 분리
- 프롬프트, 모델, 검색 방식, 크롤링 로직, API 계약 변경
- `docs/images/` 정리, `experiments/` 폴더 재배치
- 새 판매처 추가, 성능 개선, 의존성 버전 변경

LLM의 입력과 프롬프트를 바꾸지 않으므로 별도 평가 기준은 두지 않는다. 3단계에서 프롬프트나 모델 입력이 달라져야 한다면 멈추고 다시 승인받는다.

## 알려진 위험
| 위험 | 대응 |
|---|---|
| 저장소 밖 배포 설정에 옛 실행 명령이 있으면 서버가 시작되지 않는다 | 2단계 머지 전에 소유자가 확인 |
| 이동 중 다른 backend 작업이 있으면 충돌이 크다 | 2단계 동안 다른 backend PR을 열지 않는다 |
| 2단계만 끝나면 순환 import와 에이전트 간 의존이 남는다 | 의존 방향 테스트는 3단계 마지막에 추가 |

## 결정 (2026-12-23 승인)
1. 전체 이슈는 #36 하나로 관리하고, 각 PR은 `Refs #36`으로 연결한다.
2. `Test/test.py`와 `crawler_result.csv`는 2단계에서 삭제한다.
3. 저장소 밖에 `FastAPI.main:app`이나 `AutomationWorker.main:app`을 직접 적은 곳이 있는지는 2단계 PR 머지 전에 소유자가 확인한다. 소유자가 없다고 확인했다 (2026-12-23).
4. 폴더별 `CLAUDE.md`는 새 폴더에 맞춰 옮기고 나눈다. 폴더별 `TODO.md`의 남은 항목은 `backend/TODO.md`로 모으고, 완료 기록은 `docs/archive/`에 보관한다.
5. `backend/AGENTS.md`는 `backend/CLAUDE.md`와 함께 유지한다 (소유자 결정). 두 파일의 구조 설명은 같이 고친다.
6. 판매처 표 두 개는 "크레이지 11"(띄어 쓴 표기)이 한쪽에만 있었다. 같은 판매처로 보고 합친다 (소유자 확인, 2026-12-24). 띄어 쓴 표기를 쓴 경우만 동작이 달라진다: 제외 요청, 분석 검색어에서 판매처명 제거(`soccer boom` 같은 영문 별칭 포함), 판매처 카드의 이름·크롤러 코드(`사커 붐`, `레드 사커` 포함). 소유자 요청으로 `사커 붐`·`레드 사커`·`카포 스토어`도 별칭에 넣어 문장에서 인식한다 (2026-12-24).
   - 카포스토어의 병렬 검색 결과 이름 `capostore`는 크롤러 코드 `cafostore`와 다르지만, 도메인에서 만들어 지금 값을 유지한다.
