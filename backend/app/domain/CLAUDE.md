# app/domain 폴더

## 역할
판매처·조건 규칙. 외부 호출이 없고 다른 `app` 폴더를 import하지 않는다.

## 주요 파일
- `seller_normalization.py` → 판매처 이름·별칭 정규화
- `seller_selection.py` → 판매처 후보 검증과 최저가 선택. 지원 도메인·상품 일치·판매 상태·URL·가격·
  사용자 제외를 검사하며 판매가를 정상가보다 우선한다. 동률 정렬은 가격 → 판매처명 → URL이고,
  유효 후보가 없으면 `status=no_results`, `selected=None`이다.
- `condition_sanitization.py` → 사용자 입력 조건 검증·정제
