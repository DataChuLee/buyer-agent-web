# 프롬프트 분리·관리 SPEC
> 상태: 초안 (승인 전 — 아래 요구사항·인수조건·결정은 모두 제안)
> 이슈: 없음

LLM에 보내는 시스템 프롬프트 14개 중 13개가 파이썬 코드 안에 있어, 문구가 언제 왜 바뀌었는지 알기 어렵다. 모두 버전이 붙은 파일로 옮기고, 문구를 바꾸면 버전도 반드시 올리게 한다. 이번 작업에서 문구 자체는 바꾸지 않는다.

## 왜 (문제)
- 프롬프트가 코드 파일 7개에 흩어져 있다. 문구 수정과 로직 수정이 같은 diff에 섞인다.
- 버전과 변경 이유가 남는 것은 `app/rag/prompts/analysis_answer.yaml` 하나뿐이다. 답변 품질이 달라졌을 때 어느 프롬프트가 원인인지 추적 기록에서 구분할 수 없다.

## 옮길 프롬프트

| 새 파일 이름 | 하는 일 | 지금 위치 (`backend/app/`) |
|---|---|---|
| `intent_classification` | 의도·조건 추출 | `agent/condition_extraction.py` |
| `condition_values` | 조건 답변에서 값만 추출 | `agent/condition_extraction.py` |
| `supervisor` | 다음에 실행할 단계 결정 | `agent/orchestration/supervisor.py` |
| `card_response` | 카드를 본 사용자의 답 분류 | `agent/orchestration/workers.py` |
| `product_cards` | 답변 글에서 상품 카드 추출 | `agent/orchestration/workers.py` |
| `seller_cards` | 답변 글에서 판매처 카드 추출 | `agent/orchestration/workers.py` |
| `product_search` | 상품 탐색 도구 호출 | `agent/product_search_agent.py` |
| `seller_search` | 판매처 탐색 도구 호출 | `agent/seller_search_agent.py` |
| `purchase_fields` | 구매 정보 추출 | `agent/graph.py` |
| `profile_extraction` | 장기 프로필 추출 | `agent/graph.py` |
| `chitchat` | 일반 대화 | `agent/graph.py` |
| `product_guide` | 구매 가이드 답변 | `agent/graph.py` |
| `query_rewrite` | 결과가 없을 때 검색어 재작성 | `rag/rag_search.py` |
| `analysis_answer` | 분석 답변 생성 (이미 파일) | `rag/prompts/` → 이동 |

## 무엇을 (요구사항)
- 프롬프트를 `backend/app/prompts/<이름>.yaml`에 둔다. 형식은 지금의 `analysis_answer.yaml`과 같이 `name`, `version`, `changelog`, `system`이다.
- 코드는 `app/prompts`의 함수 하나로 파일을 읽는다. `app/agent`와 `app/rag`만 이 폴더를 import한다.
- 실행할 때 들어가는 값(이전 의도, 사용자 프로필, 검색 문서)은 `{이름}` 자리에 채운다.
- 모든 LLM 호출의 추적 기록에 프롬프트 이름과 버전을 남긴다. 대화 내용은 지금처럼 보내지 않는다.

## 인수조건 (테스트로 옮겨질 문장)
- [ ] 같은 입력일 때 14개 호출이 LLM에 보내는 메시지가 옮기기 전과 글자까지 같다
- [ ] 프로필에 `{`나 `}`가 들어 있어도 오류 없이 그대로 전달된다
- [ ] 문구를 바꾸고 버전을 올리지 않으면 테스트가 실패한다
- [ ] 필수 항목이 없거나 파일 이름과 `name`이 다르면 서버가 시작될 때 실패한다
- [ ] 코드에 시스템 프롬프트 문구를 직접 쓰면 테스트가 실패한다
- [ ] LLM 호출마다 추적 기록에 프롬프트 이름과 버전이 있고 대화 내용은 없다
- [ ] 실행 위치와 관계없이 파일을 찾는다 (Docker는 `/app`에서 실행)

## 결정
- **문구 변경 검사:** 버전별 문구의 해시를 테스트 자료에 적어 둔다. 같은 버전의 문구가 달라지면 실패하고, 새 버전은 새 줄로 추가한다.
- **저장 방식:** 저장소의 파일로 둔다. 외부 프롬프트 관리 서비스를 쓰면 배포 없이 바꿀 수 있지만, 리뷰와 평가를 거치지 않은 문구가 운영에 들어갈 수 있다.
- **PR 나누기:** 500줄 상한에 맞춰 둘로 나눈다. 첫 PR은 읽는 함수·검사와 `rag`·`graph.py`·`condition_extraction.py`의 프롬프트, 둘째 PR은 `orchestration/`과 탐색 에이전트의 프롬프트와 "코드에 직접 쓰면 실패" 검사다.

## 범위 밖
- 프롬프트 문구, 모델 이름, 온도 변경
- 구조화 출력의 필드 설명과, 카드 목록·검색 문서를 글로 엮는 코드 (데이터 형식이라 코드에 둔다)
- 긴 대화 정리 (다음 작업)

## 평가 기준
LLM에 보내는 메시지가 바뀌지 않으므로 답변 품질 평가는 하지 않는다. 첫 번째 인수조건이 이를 확인한다.
