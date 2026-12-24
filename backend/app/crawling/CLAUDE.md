# app/crawling 폴더

## 역할
축구용품 판매처 4곳(cafostore, crazy11, redsoccer, soccerboom)을 크롤링하고, 결과를 캐시와 ChromaDB에 저장한다.

## 주요 파일
- `sellers/<판매처>.py` → 판매처별 크롤러 (Playwright)
- `runner.py` → 여러 판매처를 함께 실행하고 결과 형식을 맞춤 (`crawl_multiple_sellers`)
- `crawl_and_index.py` → 크롤링 → ChromaDB 인덱싱, 원본 상품 캐시(`raw_items_cache.json`) 읽기·쓰기
- `crawl_registry.py` → 크롤링 이력(24시간)과 실패한 판매처(10분) 기록. 같은 조건을 다시 크롤링하지 않게 한다
- `warmup_crawler.py` → 서버 시작 때와 이후 1시간마다 `backend/warmup_keywords.yaml`의 인기 키워드 중 만료된 것만 크롤링

## 저장 위치
`CHROMA_PERSIST_DIR`, 없으면 `backend/.chroma_store`. 파일 위치로 계산하므로 이 폴더의 깊이를 바꾸면 함께 고친다
(`app/rag/vectorstore.py`도 같은 경로를 쓴다).

## 의존성
- `app/rag/vectorstore.py`, `app/domain/seller_normalization.py`
