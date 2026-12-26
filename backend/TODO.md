# TODO

- [x] (PR #44 리뷰 후속) "강남역 3번 출구" 같은 주소를 상품 번호로 보지 않음, 배송 정보를 지우는 대화는 끝날 때까지 새 채팅이 기다리고 채팅 중인 대화는 지우지 않음, `/chat`·`/chat/stream`의 429 테스트, 단일 프로세스 전제 문서화. 리뷰 기록 2026-12-24: 🔴 삭제 트랜잭션 안의 재조회가 카드 선택 답변과 교착(→ 서버 안에서 순서를 맞춤)·"두 번째가 좋아 260"이 이전 상품으로 준비됨(→ 단어 목록 대신 추출된 주소 안의 번호만 제외), 🟡 3건도 같은 변경으로 해결. 재리뷰 🟡 주소 칸에 겹쳐 뽑힌 번호·💡 스트림 닫는 순서와 테스트 반영.
- [ ] (버그, 낮은 우선순위) 구매 중 LLM이 메시지 전체를 주소로 뽑으면("2번 260 강남역 앞") 이전 상품을 유지함 → 실제 LLM으로 빈도 확인
- [x] 결제·개인정보·안정성 보강 (SPEC `docs/specs/backend-hardening.md`): 결제 세션 형식과 구매 중 상품 변경, 이벤트 루프 멈춤, 배송 정보 보관(LangSmith·브라우저·Postgres 24시간), 사용자별 호출 제한, `DATABASE_URL` 필수화, 연령대·비축구화 분류, 판매처 상품 링크, 요청하지 않은 판매처 검색 제거, 워밍업 1시간 주기 확인. Postgres 삭제 검사는 `TEST_POSTGRES_URL`이 있을 때만 돈다(로컬 PostgreSQL 16에서 확인). 리뷰 기록 2026-12-24: 🔴 비슷한 이름·다른 판매처로 바꿀 때 이전 상품으로 준비됨(→ 이름·판매처 비교, 불확실하면 되묻기)·정리 도중 실패하면 대화 전체 삭제(→ 한 트랜잭션), 🟡 구매 시작·준비 완료 뒤 메시지가 브라우저에 남음·구매 전 질문까지 지움·주문 클릭 뒤 오류를 실패로 표시·"구매 가능한 곳" 미인식, 💡 준비 중 취소·파일 읽기 — 모두 반영. 재리뷰: 🔴 "~로 할게"는 되묻지 않음(→ 기본을 되묻기로), 🟡 고를 카드가 없으면 구매 단계에 갇힘(→ 단계 종료), 💡 2건 — 모두 반영
- [x] 긴 대화 정리 (SPEC `docs/specs/recent-messages.md`): 일반 대화·구매 가이드는 최근 메시지 10개 + 저장된 최신 프로필 + 검색 조건으로 답하고, 프로필 저장은 최근 20개만 읽음. 저장된 대화와 의도 분류·상품 탐색에 가는 프로필은 그대로. 리뷰 기록 2026-12-24: 🔴 없음, 🟡 시작 때 복사된 프로필 값이 최신 프로필을 가리던 문제와 평가 채점이 느슨하던 문제를 고침. 3차 리뷰 🟡 질문에 나온 지면·브랜드가 프로필을 가리던 문제는 둘 다 구분해 보내도록 고침(소유자 결정), 프로필 조회는 3초로 제한
- [x] 평가를 OpenAI 대신 Claude가 진행(소유자 지시, 2026-12-24): 실제 그래프로 12개 대화를 돌리되 조건·프로필 추출값은 Claude가 정함. 답변 직전 입력에 필요한 정보가 바꾸기 전 12/12, 후 12/12로 남고 글자 수는 가짜 답변 기준 평균 2,134 → 1,493(실제 절감량 아님). 프로필만 추출되면 12/12, 조건만 추출되면 10/12, 둘 다 실패하면 5/12. 이 결과는 프로필 추출이 질문에 나온 값을 선호로 뽑지 않는다고 가정함: "FG랑 AG 차이가 뭐야?"에서 FG를 선호로 뽑으면 10/12로 합격선 미달(4차 리뷰에서 확인). 정답을 아는 상태로 평가했고 서비스 모델의 점수가 아님
- [x] (4차 리뷰 🟡) 프로필 추출 지침에 "질문·비교에만 나온 브랜드·지면은 제외" 추가. 서비스 모델이 따르는지는 평가로 확인 필요
- [ ] (4차 리뷰 🟡) 처음 말한 정보가 20개 밖으로 나간 대화도 평가셋에 추가
- [ ] (확인 필요) 서비스 모델의 추출·답변 점수는 아직 없음. 11·12번 문항부터 확인 → API 키가 있는 곳에서 `cd backend && python -m pytest tests/eval -m eval -s`
- [ ] (다음 작업) 포지션·플레이 스타일·발 모양을 추천 순서와 추천 이유에 반영. 발볼 같은 정보가 상품 데이터에 있는지부터 확인
- [ ] (안정성) 배송 정보 정리(`_purge_thread`)에 시간 제한이 없어, DB가 멈추면 그 대화의 새 채팅도 기다림
- [ ] (버그, 낮은 우선순위) 구매 중 어떤 상품인지 말하지 않고 "다른 걸로 할게"라고만 하면 되묻지 않고 이전 상품을 유지함 → "다른 걸/이거 말고"도 되묻기 (3차 리뷰 🟡). 상품 변경 문장은 실제 LLM으로도 확인 필요
- [ ] (개인정보) 주문 준비가 끝난 뒤 배송지를 바꾸는 메시지가 구매 노드로 가지 않고 전화번호·"주소" 같은 말도 없으면 Postgres 기한 삭제에서 빠질 수 있음
- [ ] (개인정보) 결제 워커 PC의 임시 폴더에 배송지가 보이는 결제 화면 캡처가 남음 → 완료·취소 후 삭제 검토
- [x] (이슈 #36) 3단계: 상품 규칙을 `app/domain/product_{rules,parsing}.py`로, 조건 추출을 `app/agent/condition_extraction.py`로 나눠 순환 import 제거. 판매처 표를 `seller_normalization.py` 한 곳으로 합침. 서비스 코드의 `sys.path` 수정 제거, `tests/test_dependency_rules.py`로 의존 방향 고정. 동작 변경은 한 곳: "크레이지 11"·"soccer boom"처럼 띄어 쓴 판매처명도 제외·카드·검색어 정리에서 같은 이름으로 인식 ("크레이지 11"은 소유자 확인, 자세한 범위는 SPEC 결정 6). 리뷰 기록 2026-12-24: 🔴 저장 경로 테스트가 패키지를 일부만 까는 `buyer-search` CI에서 실패 → 별도 파일로, 🟡 중복 함수·검사 허점·동작 변경 설명 — 모두 반영
- [x] (버그) "사커 붐"·"레드 사커"·"카포 스토어 말고 비교해줘"가 제외로 인식되지 않던 문제: 별칭 표에 띄어 쓴 표기 추가 (소유자 요청)
- [x] (이슈 #36) 2단계: 파일을 `app/{api,agent,rag,crawling,checkout,domain}`·`automation_worker/`·`tests/`로 이동(대응표는 SPEC). 로직은 그대로이고 import·경로·실행 명령만 바꿈. `Test/test.py`·`crawler_result.csv` 삭제, 게이트·CI·Docker 경로 갱신, `backend/CLAUDE.md`·`AGENTS.md`의 구조 그림·LLM·LangMem 설명을 실제 코드에 맞춤(`AGENTS.md`는 소유자 결정으로 유지, CODEOWNERS에 추가). 경로를 고친 실험 스크립트 9개는 검사 대상이 되어 포맷·린트·타입도 함께 정리(동작 변경 없음). 폴더가 나뉘어 동작할 수 없게 된 예비 import(`except ImportError`)는 3단계보다 먼저 제거. 옛 구조로 실제 Postgres에 저장한 대화가 새 구조에서 재개되는 것을 확인함(로컬 PostgreSQL 16, LLM은 가짜). 리뷰 기록 2026-12-23: 🔴 없음, 🟡 import 순서가 바뀌어 저장 경로를 환경 파일에만 적은 단독 스크립트가 다른 크롤 기록을 읽음(→ `crawl_registry.py`가 직접 환경 파일을 읽게 하고 회귀 테스트 추가)·안내 문서의 없는 클래스(→ 삭제) — 반영
- [ ] (하네스, 낮은 우선순위) Linux에서 `CLAUDE_PROJECT_DIR` 없이 `gate.py check`를 실행하면 상대 경로 때문에 `backend/venv`를 찾지 못함 → 루트를 절대 경로로
- [ ] (버그, 낮은 우선순위) 조건 추출이 지면이 아닌 단어("머큐리얼")를 `surface`에 채워 지면 질문을 건너뛸 수 있음 → "못 찾으면 비워 두라"는 지침 검토
- [x] (버그, 코드 규칙으로 제거. 실제 LLM 재측정은 아직) 라우팅: 요청하지 않은 seller_search를 붙이는 LLM 추출 오류('미즈노 20만원 이하 HG 축구화 보여줘' 3/3 재현, 상품 탐색 단독 요청)
- [x] 상품 탐색 카드의 `url`이 실제 상품 주소가 아니라 네이버 검색 링크임(`format_product_search_results()`가 주소를 넣지 않음)
- [ ] 뉴발란스처럼 `SERIES_BRAND`에 시리즈가 없는 브랜드는 시리즈 목록에 안 걸리는 실제 상품이 조용히 걸러짐
- [x] DB 데이터 품질(이미 저장된 연령대는 다시 크롤링될 때 고쳐짐): 비축구화가 `product_category=축구화`로 들어오고(예: 'WE 베이스 티'), 상품명 '쥬니어'인데 `age_group=성인용`인 문서가 있음 → 크롤 단계 분류가 근본 해결
- [ ] 실패 캐시가 프로세스 메모리 기준이라 워커가 여러 개면 워커마다 한 번씩 타임아웃을 겪음 → 필요하면 파일로 이동
- [x] (이슈 #36) 폴더별 안내 문서 이름을 `CLAUDE.md`로 통일, 구조 정리 SPEC(`docs/specs/backend-structure.md`) 승인
- [x] (이슈 #36) backend 구조 정리 0단계(테스트 기준선은 SPEC에 기록함): 멈춘 대화 재개 테스트 `Test/test_graph_resume.py` 추가 — 전체 그래프를 단계마다 새로 만들어 상품·판매처·분석 리뷰를 재개, 저장 데이터에 backend 모듈 경로가 없음, 노드·`@task` 이름 고정. 리뷰 기록 2026-12-23: 🔴 없음, 🟡 실제 조건 추출 노드·마지막 재개 이후·backend 전체 모듈까지 검사 → 반영. 미반영 💡: 짧은 최상위 모듈 이름(`test` 등)이 import되면 `example.test` URL과 겹쳐 오탐 가능. 한계: `MemorySaver` 기준이라 실제 Postgres 저장은 검사하지 않음
- [x] (이슈 #36) 1단계 PR 1: `State`·`Tools`·`Crawling`·`AutomationWorker` 포맷·린트·타입 정리. mypy가 backend 파일을 두 모듈로 보고 멈추던 문제를 `pyproject.toml`의 import 기준 폴더로 해결 — import가 풀리면서 backend 전체 오류가 35개에서 50개로 드러남. 이중 import는 3단계에서 없애므로 `type: ignore[no-redef]`로 표시. 동작 변경은 한 곳: 판매처 태스크 자체가 취소되면 전체가 `TypeError`로 끝나는 대신 그 판매처만 `errors`에 기록. 리뷰 기록 2026-12-23: 🔴·🟡 없음(이 기록 보완만 반영)
- [ ] (버그, 낮은 우선순위) `app/crawling/runner.py`의 `_run_async_in_new_loop`가 `except Exception`만 잡아, 크롤러 안에서 `CancelledError`가 나면 원인이 `NoneType` 오류로 가려짐
- [x] (이슈 #36) 1단계 PR 2: `Agent`·`Test`·`benchmarks` 포맷·린트·타입 정리로 backend 전체 `ruff`·`mypy` 위반 0개. 동작 변경 없음. 소유자 결정(2026-12-23)으로 나누지 않고 한 PR에 담아 500줄 상한을 넘김. 취소된 판매처만 `errors`에 기록되는지 보는 테스트 추가(PR #40 리뷰 후속). mypy는 backend 패키지가 설치된 환경에서도 확인해야 CI와 같은 결과가 나옴
- [x] (테스트) `tests/test_graph_resume.py`: `_stored_bytes`가 모르는 타입이면 실패, 이름 고정 실패 메시지에 이유 추가
- [ ] (테스트) 셸에 `LANGSMITH_TRACING=true`가 있으면 테스트가 추적 서버로 연결을 시도함(`setdefault`를 쓰는 테스트 파일 11개) → 공통 `conftest.py`에서 강제로 끄기
- [x] (이슈 #36) `backend/CLAUDE.md`·`AGENTS.md`의 작업 기록 위치를 게이트와 같은 `backend/TODO.md`로 통일
- [x] (하네스, 이슈 #14) claude-review가 하위 폴더 지시 파일(`backend/Claude.md`·`AGENTS.md`·하위 `.claude/`)도 기본 브랜치 판으로 덮게. Ruleset에 Code Owners 리뷰·관리자 PR 우회 설정(사용자 실행)
- [x] (보안, PR 2/2) 채팅 API에 로그인 검증 연결: `/chat`·`/chat/stream`은 유효한 로그인이 없으면 401, 본문 `user_id` 대신 토큰의 `sub`를 쓴다. Next.js 라우트는 `Authorization`을 전달. 500·SSE error·502 응답에서 예외 원문과 백엔드 주소 제거, `AUTH_DISABLED`만 켜져 있으면 서버 시작 거부(로컬은 `AUTH_DISABLED_LOCAL_ONLY` 함께 필요). 배포 시 백엔드에 `SUPABASE_URL` 필요, 프론트·백엔드 동시 배포. 리뷰 기록 2026-12-23: 🔴 없음, 💡 미반영: `/chat/stream`의 상태 조회 실패 응답 형식, `AutomationWorker`의 `str(exc)` 응답.
- [x] (보안) 사용자별 호출 횟수 제한 없음 — 로그인한 사용자의 과다 호출(LLM 비용)을 막으려면 필요.
- [x] (보안, PR 1/2) Supabase 로그인 검증 모듈 `FastAPI/auth.py`(JWKS + 레거시 HS256). 가짜 kid로 공개키 재조회를 남용하지 못하게 최소 간격 10초, 조회 실패해도 기존 키 유지, 조회 장애는 503. 리뷰 기록 2026-12-23: 🔴 없음, 🟡 반영 완료. 채팅 API 연결은 PR 2/2.
- [ ] (보안, 낮은 우선순위) `app/api/auth.py` 공개키 조회가 10초 넘게 걸리면 모르는 kid 요청이 차례로 재조회함 → 간격을 조회 완료 시각부터 재고 대기 상한 두기. 조회가 계속 실패하면 기존 키를 기한 없이 씀 → 최대 유지 시간 검토. 익명 로그인을 켜면 `is_anonymous` 거부 검토.
- [x] (frontend, 이슈 #16 PR 1) 랜딩·로그인 디자인 정리 1·2단계: Pretendard·`lang="ko"`·오로라 제거·테마 깜빡임 제거·브랜드/표면/라운드 토큰·파랑 계열 제거·lint 오류 2개 수정. 리뷰 기록 2026-12-04: 🔴 없음, 🟡 Hero 높이가 CSS 순서에 기댐(→ `fullHeight` prop)·구매 카드 보조 버튼 알약 모양·"선택 완료" hover 대비 — 모두 반영, 💡 완료 아이콘 색 반영. 미반영 💡: 인라인 script 개발 모드 콘솔 확인, 테마 아이콘 첫 프레임, README 폰트 라이선스 한 줄, 쓰이지 않는 `fillValue` prop 정리
- [x] (frontend, 이슈 #16 PR 2) 3단계 문구: 축구화 도메인 랜딩 카피·실험 수치 출처·로그인 한국어·대시보드 고지·마이크 버튼 삭제 (`agent/16-landing-copy`). 리뷰 기록 2026-12-04: 🔴 기능 카드 "사이즈·연령대를 먼저 물어봄"이 실제 필수 조건(브랜드·예산·지면)과 다름 → 수정, 🟡 Features 부제 지시어·Results 제목 범위·히어로 되묻기 표현 → 수정, 💡 로그인 오류 고정 한국어 문구·히어로 "사이즈" 표현 → 반영
- [x] (frontend, 이슈 #19 PR 1) 대화창 정리: 모바일 전송 버튼 잘림(입력칸 `min-w-0`), 영어 문구 한국어로, 원인별 오류 문구(`lib/chat-display.ts`, 내부 주소 비노출), 내부 에이전트 이름 숨김, 완료 단계 취소선 제거, 사이드바 미리보기 마크다운 제거·대기 문구, 작은 제목 대문자·자간 제거. #16 후속(영어 alt, `fillValue` 제거, README Pretendard 라이선스) 함께 처리. 리뷰 기록 2026-12-04: 🔴 없음, 🟡 자동 주문 오류에 영어 원문 노출(→ 고정 한국어 문구)·stripMarkdown이 한글 옆 밑줄을 강조로 오인(→ `*`/`_` 규칙 분리, 회귀 테스트) — 모두 반영, 💡 done 이후 스트림 오류가 답변을 덮어씀 → 반영. 미반영 💡: HTTP 오류 본문 읽는 중 중지, localStorage에 남은 예전 영어 제목·오류 문구(알려진 제한)
- [x] (frontend, 이슈 #19 PR 2) 대화창 라이트 모드: 테마별 색 토큰(`ink`, `surface-*`, `globals.css` `@theme inline`) + 필요한 곳만 `dark:` 변형, 상단바에 테마 버튼(`ThemeToggle` 재사용). 다크 화면은 테마 버튼 자리 말고 픽셀 차이 0, 라이트 최소 명암비 4.65. 리뷰 기록 2026-12-04: 🔴 없음, 🟡 다중 선택 체크 표시가 초록 위 남색(→ `stroke-white`)·판매처 버튼 다크 hover 색 변화(→ `dark:hover:bg-slate-100` 유지) — 반영, 🟡 `color-mix` 미지원 구형 브라우저에서 반투명 대신 단색(Tailwind v4 지원 범위 밖, PR에 제한으로 기록), 💡 라이트 링크 hover 색 → 반영. 미반영 💡: 중복 `dark:text-slate-600`, 라이트 그림자, `color-scheme`(다크 스크롤바 픽셀이 바뀌어 별도 이슈)
- [x] (frontend, 이슈 #24) 랜딩 문구에서 AI 같은 표현 정리: 히어로를 실제 질문형("나이키 10만원대 FG, 어디가 제일 쌀까?")으로, 틀에 박힌 표현·시스템 설명·중복 단어 제거, 기능 부제 삭제, 히어로 부제·실험 제목 `text-balance`. 수치·버튼 유지. 리뷰 기록 2026-12-06: 🔴 없음, 🟡 카드 3 "상품 페이지에서 확인한 내용"이 실제(검색 목록의 7개 항목)보다 넓게 읽힘 → 소유자 결정으로 "판매처에서 모은 상품 정보로" 수정. 후속으로 같은 PR에 반영: "먼저 물어봐요" 반복(히어로 부제 두 번째 문장 삭제), 실험 부제에 Buyer Agent 이름. 미반영 💡: "재측정/다시 재 보니" 겹침 → #26에서 처리
- [x] (frontend, 이슈 #20) 축구화 캐릭터 로고 교체: 인라인 SVG `BrandLogo`(시안 3-A, `useId` 그라데이션), 랜딩·로그인·사이드바 왼쪽 위는 로고만(`aria-label="BuyerAgent 홈"`), 답변 아바타도 새 로고, `app/icon.svg`·`favicon.ico` 교체, `BackButton`·`Buyer_Agent_Image.png` 삭제. 리뷰 기록 2026-12-06: 🔴 없음, 🟡 SPEC에 확정 색 미반영(→ 1절에 추가)·로그인 1440px 캡처 누락(→ 추가) — 반영. 미반영 💡: `brand-logo.tsx`와 `icon.svg` 그림이 두 벌(바꿀 때 함께 갱신 필요), 로고 링크 `focus-visible` 표시, iOS `apple-icon.png`(뒤 두 개는 #26에서 처리)
- [x] (frontend, 이슈 #26) 화면 후속 4건: 새로고침 시 대기 중 답변을 끊긴 오류로 정리(`settleInterruptedMessages`, 재현 확인 후 수정), 다크 모드 낮은 명암비(`dark:text-slate-500/600` → `slate-400`, 완료 단계 `ink/50`, 최솟값 2.13 → 4.76:1), 로고 링크 4곳 `focus-visible` 링·`apple-icon.png`(180×180), 랜딩 "다시 재 보니" → "다시 넣어 보니". 리뷰 기록 2026-12-06: 🔴 없음, 🟡 `settleInterruptedMessages` 시그니처가 추가 필드를 숨겨 테스트에 TS2339(→ 제약 확장, 반영)·받던 도중 끊긴 답변은 받은 글자만 오류로 남고 끊김 안내가 없음(승인 SPEC대로 유지, 소유자 결정 대기), 💡 불러올 때 `content`가 문자열이 아니면 예외로 기록이 지워짐(→ 형식 확인 추가, 반영). 미반영 💡: 탭 두 개를 열면 다른 탭의 스트리밍 메시지를 끊긴 오류로 정리(그 탭 화면에만 남음, 탭 동기화 없음), 선택지 체크박스 다크 테두리 `slate-600` 명암비
- [x] (frontend, 이슈 #28 PR 1) 결과 카드를 가격 비교표로: `components/comparison-table.tsx`(최저가 표시·가격 오름차순·가격 한 번·텍스트 링크, 표 너비 672px 기준 컨테이너 쿼리), 신발 그림 카드 `analysis-cards.tsx` 삭제, 가격 읽기·최저가·조건 문장 함수 `lib/price-comparison.ts` + 단위 테스트(조건 문장 함수는 PR 2 빠른 선택에서 사용). 결과 화면 검사 16/16(Playwright, 가짜 로그인·예시 대화). 리뷰 기록 2026-12-07: 🔴 (PR 2 범위) 실험 막대 비례 깨짐 → PR 2에서 수정, 🟡 `parsePrice`가 모든 숫자를 이어 붙임 → 첫 숫자 덩어리·0 이하 null, 🟡 링크 이름 구분 없음·표 머리줄 낱글자 → `aria-label`·`aria-hidden` — 반영, 💡 최저가 줄 배경 제거 → 반영. PR 분할 중 발견·수정: 컨테이너 쿼리 상자가 내용 너비를 부모에 전하지 않아 대시보드 답변 상자 안에서 표가 2px로 접힘(이전 화면 검사가 표 너비를 보지 않아 놓침) → 표 `w-full` + 비교표가 있는 답변만 답변 상자 `w-full`, 검사에 표 너비 확인 추가. 미반영 💡: 링크 `aria-label`이 보이는 글자 "판매처에서 보기"를 포함하지 않음(WCAG 2.5.3, sr-only 보조 문구로 바꾸면 됨)
- [x] (frontend, 이슈 #28 PR 2) 랜딩 히어로를 문장 + 비교표 예시("예시 화면") 2단으로, 01·02·03 섹션·작동 방식 버튼 삭제, 기능 카드는 테두리 없는 목록, 실험 결과는 값에 비례하는 막대, 헤드라인 단색, 대시보드 빈 화면 추천 칩을 브랜드·지면·예산 빠른 선택(`quick-conditions.tsx`)으로, 다크 배경·표면 토큰을 녹색 기운(`#0b120e` 계열)으로. 화면 인수조건 43/43(Playwright). 리뷰 기록 2026-12-07: 🔴 실험 막대가 수치 글자와 같은 flex 줄에서 줄어들어 비례가 깨짐(390px에서 정확도 막대 두 개 길이가 같음) → 트랙 안 막대로 수정, 💡 빠른 선택 focus 링 → 반영. 미반영 💡: 승인 창 `--surface-raised` 남색 기운, 라이트 랜딩 배경 `neutral-50` 토큰화

- [x] (하네스, 이슈 #4 일부) claude-review가 `.claude/`·`CLAUDE.md`·MCP 설정을 기본 브랜치 판으로 덮고 돌게, `id-token: write` 제거, CODEOWNERS 추가. 리뷰 기록 2026-11-29: 🔴 HARNESS.md의 agent-fix 설명 정정, 🟡 덮는 경로 확대·`git reset`으로 staged 정리, 💡 순서 검사 assert·`.gitignore` 소유 — 모두 반영. 3차 🔴: 2차 제안으로 넣은 `skip-worktree`가 action 복원을 조용히 깨뜨림(로컬 재현) → 제거하고 테스트로 금지
- [ ] (하네스 후속) 리뷰 job에서 PR이 `.claude/**/*.py`를 바꾸면 base 판 Stop 훅이 없는 pytest·mypy로 block할 수 있음 → gate가 리뷰 job 환경변수를 보고 stop 검사를 건너뛰게 (#14 이후 head에만 있는 하위 `.claude/**/*.py` 삭제도 같은 원인)
- [ ] (하네스, 이슈 #4 후속) agent-fix 에이전트가 `git add -A`·`commit -a`로 action이 되돌린 `.claude/`를 커밋해 하네스 변경 PR을 되돌릴 수 있음

- [x] `Test/test_product_search_notebook.py`: `Product_Search.ipynb`가 git 미추적(`backend/*.ipynb`)이라 CI에서 7개가 FileNotFoundError로 실패 → 노트북이 없으면 클래스 전체 skip (로컬에서는 그대로 검사)

- [x] Added `benchmarks/measure_rag_embedding_cache.py`: an isolated retrieval benchmark that records uncached, cache-cold, and cache-warm mean/p50/p95 latency plus hit rate in JSON.
- [x] Added `benchmarks/measure_rag_filter_compliance.py` and `measure_chat_stream_e2e.py`: separate structured-condition compliance from SSE first-event/completion latency, with JSON reports and explicit measurement scopes.
- [x] `measure_chat_stream_e2e.py` can launch a temporary local uvicorn server with `FastAPI.loop_factory:selector_loop_factory`, avoiding the Windows Psycopg/ProactorEventLoop startup conflict before measuring SSE latency.
- [x] Added `--in-memory-state` to the local SSE benchmark so API/agent/SSE latency can be measured when Supabase is unavailable; reports explicitly identify the state backend.
- [x] SSE E2E benchmark now writes a JSON diagnostic report on startup/request failures and permits a one-run prompt diagnosis before repeated measurements.
- [x] Added `benchmarks/measure_indexed_rag_agent_e2e.py`: measures the production Product Analysis Agent's indexed RAG path (retrieval → CRAG → answer generation → Self-RAG) with live crawling excluded and scope recorded in JSON.
- [x] Indexed RAG E2E benchmark supports `--case-report` to reuse a successfully retrievable case during repeated runs instead of repeating external case discovery.
- [x] Fixed RAG result-state consistency: embedding/Chroma failures now raise `RagRetrievalError` and return a distinct temporary-search-failure response instead of being misreported as no matching products; added regression coverage and filter-alignment diagnostics.
- [x] Re-ran the fixed indexed RAG agent path for five successful samples (one retrieved document per run), recording stage and total p50/p95 latency in `benchmarks/results/indexed_rag_agent_e2e_20260822T200205Z.json`.
- [x] Added `benchmarks/measure_crawl_index_cache.py`: measures exact repeated requests through the production crawl-and-index registry using an isolated temporary registry, and records live cache-miss versus cache-hit p50/p95 without changing existing cache entries.
- [x] Measured Soccerboom crawl-and-index cache across three live miss/hit pairs: miss p50 70,479.84ms and hit p50 7.61ms (20 products each miss); report `benchmarks/results/crawl_index_cache_20260823T031408Z.json` explicitly excludes LangGraph/RAG/LLM/HTTP stages.

- [x] `Multi_Agent_Orchestration.ipynb` cell20 그래프 시각화가 Mermaid 원문 텍스트 대신 노트북 이미지 출력 우선으로 동작하도록 수정
- [x] `Multi_Agent_Orchestration.ipynb` Seller Search 캐시 테이블에서 `crazy11` 같은 seller code를 한글 판매처명으로 정규화하도록 수정
- [x] `Multi_Agent_Orchestration.ipynb` SS auto_select 하드코딩 제거: Seller Search 표의 최저가 판매처를 자동 선택하도록 수정
- [x] `Multi_Agent_Orchestration.ipynb` PA review 카드 키 매핑 수정: `name/price/url`을 `product_name/product_price/product_url`로 전달
- [x] `Product_Search.ipynb`에 `Agent/product_search_agent.py`의 Tavily advanced 검색/필터링 로직 반영
- [x] `Product_Search.ipynb` PowerShell 파이프 재작성 중 깨진 한글 인코딩 복구
- [x] `Product_Search.ipynb` Product Search 기본 테스트를 시리즈 추천으로 복원하고 가격 필터 없는 Tavily 원본 확인 셀 추가
- [x] `Product_Search.ipynb` Tavily 도구 원본을 RAW/PRICE_DETECTED/PRICE_FILTERED로 비교하고 카포스토어 도메인을 `capostore.co.kr`로 수정
- [x] `Product_Search.ipynb` 판매처별 Tavily 도구 4개를 LCEL `RunnableParallel`로 병렬 실행하도록 수정
- [x] `Product_Search.ipynb` 병렬 Tavily 결과에 score/URL/키워드 기반 후보 필터와 LCEL LLM 시리즈 구조화 추출 셀 추가
- [x] `Product_Search.ipynb` 후보 필터에서 판매처별 top-k 보존을 제거하고 URL 제외 후 `score >= 0.35` 기준으로 단순화
- [x] `Product_Search.ipynb` 구조화 추출을 후보별 `abatch` 호출에서 필터 결과 전체 context 기반 단일 `ainvoke` 호출로 단순화
- [x] `Product_Search.ipynb` LLM 입력을 일반 text context에서 상품명/판매가가 매칭된 product item JSON으로 변경
- [x] `Product_Search.ipynb` LLM Chain을 제거하고 product item JSON을 rule-based 브랜드/가격/지면/시리즈/URL 필터로 정규화
- [x] `Product_Search.ipynb`에서 검증한 rule-based Product Search 파이프라인을 `Agent/product_search_agent.py`에 반영하고, 노트북에서 모듈 파이프라인/전체 에이전트 실행을 테스트할 수 있는 셀 추가
- [x] Product Search 가격대 필터를 `판매가` 단독 비교에서 `판매가` 또는 `소비자가` 매칭으로 보정하고, 필터 탈락 사유(`rejection_summary`, `rejected_products`)를 에이전트/노트북 출력에 추가
- [x] `Product_Search.ipynb` Agent 모듈 테스트 셀에 `importlib.reload()`를 추가해 Jupyter 커널의 오래된 `Agent.product_search_agent` 캐시로 `rejection_summary` 키가 누락되는 문제 방지
- [ ] 오프라인 환경에서 `draw_mermaid_png()`가 실패하면 로컬 Mermaid 렌더러 설정 검토
- [ ] 레드사커 `머큐리얼 베이퍼 15 TF` exact raw item을 캐시에 포함하려면 크롤러/웜업 데이터 갱신 필요
- [x] 서비스(`FastAPI/main.py`, `AutomationWorker/main.py`)·테스트·벤치마크 어디서도 import되지 않는 구버전 코드 제거(2026-10-28):
  구버전 에이전트 6개(`orchestrator_agent*.py`, `LangGraph_orchestrator_agent.py`, `sub_agent*.py`, LangMem 원본 그래프),
  `MCP/`·`Chain/`·`Userprofile/` 폴더, `Tools/tool.py`, `State/AgentState.py`, 레거시 `main.py`, `Crawling/crawling.py`,
  미사용 `Agent/orchestration/types.py`, 실험용 노트북 6개. 테스트 169개 통과. 내용은 git 기록에서 복구 가능.
- [x] 배포 설정 정비(2026-10-28): `Dockerfile`이 레거시 `main.py`(구 `/buyer-agent/buyer_agent_0313`만 제공)를 실행하던 것을
  `FastAPI.main:app`으로 교체하고 미사용 MCP npm 설치 제거. `.dockerignore`가 `State/`를 빼서 현재 그래프 import가 실패하던 문제 수정.
  `requirements.txt`에 `DATABASE_URL` 경로가 쓰는 `langgraph-checkpoint-postgres`/`psycopg`/`psycopg-binary`/`psycopg-pool` 추가(venv 버전 고정).
- [ ] Docker 이미지 빌드 실제 검증(Docker Desktop 미실행으로 미확인). `.dockerignore`에 `.chroma_store/`, `benchmarks/results/` 제외 여부 검토.
- [x] 서비스 코드 최소화(2026-10-28): 저장소 어디서도(또는 테스트에서만) 쓰이지 않던 함수·상수·import 제거 —
  진단 포맷터/진단 실행기, 중복 `build_product_search_query`(워커와 같은 로직), `web_search_cache.py` 모듈 전체,
  `is_no_seller_result_answer`, `replace_seller_aliases_in_query`, `select_cheapest_seller_from_markdown`, 미사용 상수들.
  관련 테스트 6개와 CI 경로 정리. 프런트엔드는 미사용 컴포넌트 2개(`components/ui/`), 백엔드에 없는 엔드포인트를 부르던
  `/api/buyer-agent/test` 라우트, 미사용 import/변수 제거. 백엔드 테스트 163개 통과, `next build` 통과.
- [ ] `app/domain/seller_selection.select_cheapest_seller`(결정론적 최저가 선택)는 서비스 경로에 연결돼 있지 않고 테스트에서만 쓰임 — 연결 또는 제거 결정 필요.
- [x] (frontend, 이슈 #32) 비교표 썸네일 정리: `components/product-thumbnail.tsx`(이미지 없거나 불러오기 실패 시 같은 크기 "이미지 없음" 상자), 결과에 이미지가 하나라도 있을 때만 모든 줄에 썸네일 칸, 넓은 표 64px(상품명 왼쪽)·좁은 표 48px(둘째 줄 판매처·사이즈 왼쪽). 화면 인수조건 13/13 + 기존 비교표 검사 16/16(Playwright, 가짜 로그인·예시 대화, 이미지 주소는 가로채서 응답·404). 리뷰 기록 2026-12-07: 🔴 없음, 🟡 실패 상태가 주소가 바뀌어도 남음(→ 실패한 주소를 기억), 🟡 줄마다 넓은 표용·좁은 표용 썸네일을 둘 다 렌더링하는 이유 주석 → 반영. 미반영 💡: 표시 방식을 부모가 정하도록 통일, 화면 검사 스크립트를 저장소에 두기(별도 이슈 검토)
