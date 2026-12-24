# app/rag 폴더

## 역할
ChromaDB에 저장된 상품 문서를 검색하고, 분석 답변을 만들고 검사한다.

## 주요 파일
- `vectorstore.py` → 인덱싱(`app/crawling`)과 검색이 함께 쓰는 Chroma 인스턴스
- `rag_search.py` → `app/agent/product_analysis_agent.py`가 쓰는 검색·답변 생성. 결정적 검사도 포함:
  `filter_non_shoe_docs`(생성 전 장갑·축구공 등 비축구화 제외. 판정 규칙은 `app/domain/product_rules.py`), `answer_cites_only_docs`(생성 후 답변의
  가격·URL이 문서에 있는지 코드로 검사), `rewrite_analysis_query`(문서가 하나도 안 남았을 때 재검색 질의 재작성).
  예전 LLM 채점(CRAG/Self-RAG)은 ablation에서 효과가 없어 대체됨
- `prompts/analysis_answer.yaml` → 답변 생성 프롬프트(버전·changelog). 버전을 trace 메타데이터로 남긴다
