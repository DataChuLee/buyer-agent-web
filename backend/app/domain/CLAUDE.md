# app/domain 폴더

## 역할
상품·판매처·조건 규칙. 외부 호출이 없고 다른 `app` 폴더를 import하지 않는다.

## 주요 파일
- `product_rules.py` → 브랜드·시리즈·지면·가격 표와, 상품명·질의에서 그 값을 읽는 함수
- `product_parsing.py` → 검색 결과 텍스트를 상품 항목으로 읽고, 요청 조건으로 거르고, 중복을 없앤다
- `seller_normalization.py` → **판매처 표(`SELLER_CANONICALS`)는 여기 한 곳에만 둔다.** 표시 이름·크롤러 코드·도메인·별칭과
  이름 정규화. "크레이지 11"처럼 띄어 쓴 표기도 같은 판매처로 본다(띄어 쓴 형태를 `aliases`에 적어야 문장에서 인식한다). 카포스토어는 크롤러 코드(`cafostore`)와 도메인(`capostore.co.kr`) 철자가 다르다
- `seller_selection.py` → 판매처 후보 검증과 최저가 선택. 지원 도메인·상품 일치·판매 상태·URL·가격·
  사용자 제외를 검사하며 판매가를 정상가보다 우선한다. 동률 정렬은 가격 → 판매처명 → URL이고,
  유효 후보가 없으면 `status=no_results`, `selected=None`이다.
- `condition_sanitization.py` → 사용자 입력 조건 검증·정제
