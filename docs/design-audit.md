# Buyer Agent 프론트엔드 "AI 티" 점검 보고서

- 점검일: 2026-12-04 · 대상: `frontend/` (Next.js 16, Tailwind v4) · 범위: 점검만, 코드 수정 없음
- 사용 도구: 디자인 플러그인(frontend-design, UI Design Review, Design)은 **설치되지 않아 사용하지 못함**. 같은 관점(AI 생성 UI 클리셰, 타이포·색·위계·카피)으로 직접 점검.
- 렌더 확인: 로컬 `npm run dev` + Playwright(Chromium)로 `/`, `/auth` × 데스크톱 1440 / 모바일 390 × 라이트 / 다크, 8장 촬영 성공. 콘솔 오류 없음. Supabase 환경변수 없이 촬영함(두 화면 모두 키 없이 렌더됨). 캡처는 `docs/images/design-audit/`에 1배율로 줄여 저장.
- **`/dashboard`는 렌더 미확인**: 로그인하지 않으면 `/auth`로 이동함(`app/dashboard/page.tsx:165`). 해당 항목은 코드만 보고 판단함.

표기: 🖼 렌더 확인 · 📄 코드만 확인

---

## 검토 이력
- 1차 작성 후 코드·README·에셋과 다시 대조해 수정함: 서비스 도메인(축구화) 반영(H4·L6·L9), 개인화 기능 존재 확인(H4), 측정값 표현 정정(L3), 테마 토글 이모지와 ChatGPT식 고지 문구 추가(L9·L10), 색상 출처 정정(M5).

## 한 줄 요약
"흰 바탕 + 파랑→보라 그라데이션 + 아이콘 카드 6칸 + 01·02·03 단계 + 검은 알약 버튼 + 근거 없는 홍보 문구"는 2024~25년 AI가 만든 랜딩 페이지의 기본형입니다. 여기에 깨진 장식(오로라 배경)과 폰트 설정 오류가 겹쳐, **템플릿을 그대로 붙여 넣고 다듬지 않은 화면**으로 보입니다.

---

## 🔴 높음: 첫인상을 바로 결정하는 항목

| 데스크톱 랜딩 (라이트) | 모바일 상단 |
|---|---|
| <img src="images/design-audit/landing-desktop-light.png" width="420"> | <img src="images/design-audit/landing-mobile-top.png" width="260"> |

### H1. 오로라 배경이 깨져 히어로 위아래가 텅 비어 있음 🖼📄
- 근거: `components/main/hero.tsx`가 `--blue-500`, `--white`, `animate-aurora`를 쓰는데 프로젝트 어디에도 정의되어 있지 않음. Tailwind v4 변수 이름은 `--color-blue-500`. 실제 렌더에서 해당 요소의 `background-image: none`, `animation: none`. 캡처([라이트](images/design-audit/landing-desktop-light.png)·[다크](images/design-audit/landing-desktop-dark.png))를 보면 화면 높이(`min-h-screen`)만큼 빈 영역이 생기고 첫 섹션이 화면 밖으로 밀려남.
- AI 티인 이유: Aceternity UI의 "Aurora Background" 코드를 그대로 가져온 흔적. 장식이 작동하지 않아 의도 없이 빈 공간만 남음.
- 수정안: 오로라를 **고치지 말고 지울 것**. 히어로를 `min-h-[70vh]` 정도로 줄이고, 그 자리에 실제 제품 화면(대화 → 조건 칩 → 비교 카드) 캡처나 짧은 데모를 넣음. 난이도: 낮음.

### H2. 파랑→보라 그라데이션을 브랜드 색처럼 사용 🖼📄
- 근거: 헤드라인 "Buyer Agent"(`app/page.tsx`), 이니셜 아바타(`navbar.tsx`), 봇 아이콘(`app/dashboard/page.tsx:871`) 등 4곳에서 `from-blue-* to-violet-*` 사용.
- AI 티인 이유: AI 제품에서 가장 흔한 색 조합이라 보는 순간 "AI 템플릿"으로 읽힘.
- 수정안: 브랜드 색을 하나 정함(쇼핑·가격 맥락이면 따뜻한 오렌지나 딥 그린 등 파랑·보라가 아닌 색). 그라데이션은 모두 단색으로 바꿈. 난이도: 낮음.

### H3. 폰트 설정이 깨지고 한글 폰트가 없음 🖼📄
- 근거: `layout.tsx`에서 Geist를 불러오지만 `globals.css`의 `body { font-family: Arial }`가 덮어써서 실제 본문 폰트는 Arial이고 한글은 시스템 기본 폰트로 표시됨(렌더에서 확인). `<html lang="en">`. 헤드라인은 손글씨 폰트 Indie Flower(영문).
- AI 티인 이유: 손글씨 영문 헤드라인 + 고딕 한글 본문 + Arial 조합이라 하나의 의도로 고른 폰트로 보이지 않음. "Your Personal Buyer Agent"는 한국어 서비스에서 맥락 없는 영어 슬로건임.
- 수정안: `body` 폰트 규칙 삭제, 한글 폰트(Pretendard, SUIT, 또는 `next/font`의 Noto Sans KR) 하나를 기본으로 지정, `lang="ko"`. Indie Flower는 제거하고 헤드라인을 한국어로 바꿈(예: "말만 하면, 비교는 에이전트가"). 난이도: 낮음.

### H4. 랜딩 문구가 실제 서비스와 다르고 근거가 없음 🖼📄
- 도메인 불일치: README와 대시보드(`app/dashboard/page.tsx` "어떤 축구화를 찾고 계세요?", 추천 칩 3개 모두 축구화)는 **축구화 전용**인데, 랜딩은 "요즘 핫한 노트북", "가성비 좋은 무선 이어폰"을 예로 든 범용 쇼핑 서비스처럼 소개함. 랜딩에서 들어온 사용자는 대시보드에서 바로 어긋남을 느낌.
- 근거(`app/page.tsx`): "수천 개의 상품을 스캔", "수백 개의 상품을 분석", "이미 수많은 사람들이… 아끼고 있어요", "검증된 판매자만", "언제든 24시간", "쇼핑이 이렇게 쉬워도 되나요?". ("쓸수록 취향을 더 잘 파악"은 backend에 개인화 그래프 `LangGraph_buyeragent_with_personalization.py`가 있으므로 실제 서비스에 연결되어 있는지만 확인하면 됨.)
- AI 티인 이유: LLM이 기본으로 쓰는 과장 표현과 가짜 사회적 증거. 정작 README에 있는 **실제 근거 수치**(같은 축구화 구매 질문에서 ChatGPT Agent 대비 답변 속도 3.38배, 조건 정확도 96.83% vs 88.89%)는 랜딩에 없음.
- 수정안: 축구화 구매 에이전트로 문구를 바로잡음(예: "브랜드·가격대·지면(FG/AG)·사이즈를 말하면 판매처까지 비교"). 파이프라인 기준 3가지 ① 조건 추출과 후속 질문 ② 여러 판매처 가격 비교 ③ 근거를 보여 주는 비교 분석. 가짜 사회적 증거 대신 README 실험 수치를 출처(논문·실험 조건)와 함께 사용. 난이도: 중간(카피 작업).

---

## 🟡 중간: 템플릿처럼 보이게 만드는 구조

<img src="images/design-audit/auth-desktop-dark.png" width="520" alt="로그인 화면 (다크)">

### M1. 아이콘 + 연파랑 둥근 사각형 6칸 기능 카드 🖼
- 모양과 크기가 같은 카드 6개(Search, TrendingUp, Sparkles, Zap, Shield, Clock)가 같은 비중으로 나열됨. Sparkles(✨) 아이콘은 그 자체로 AI 표식.
- 수정안: 핵심 기능 3개만 남기고, 각 기능을 실제 화면 일부(조건 칩, 가격 비교표, 근거 인용 카드)와 함께 좌우 교차 배치. 아이콘 타일은 제거.

### M2. 01·02·03 원형 번호 3단계 + 모든 섹션 가운데 정렬 🖼
- 모든 섹션이 "가운데 정렬 제목 → 회색 부제 → 그리드" 순서를 반복해 리듬이 단조로움. 3단계 설명은 M1과 내용이 겹침.
- 수정안: 3단계 섹션을 실제 대화 예시 하나(사용자 문장 → 에이전트 질문 → 결과 카드)로 바꿈. 섹션마다 정렬과 밀도를 다르게 함.

### M3. 모든 요소가 알약·큰 라운드 + 유리 효과 🖼📄
- `rounded-full` 43회(`app`·`components` 전체), `rounded-2xl/3xl`, `backdrop-blur`, `bg-white/[0.04]`, `shadow-2xl`. 버튼·토글·뒤로가기·입력창·칩이 전부 알약 모양임.
- 수정안: 라운드를 2단계(예: 6px, 12px)로 정해 토큰화. 알약 모양은 칩에만 사용. 유리 효과는 입력창 한 곳에만 남김.

### M4. 로고가 어두운 사각형 이미지로 보임 🖼
- `public/Buyer_Agent_Image.png`가 투명 배경이 아닌 남색 사각형이라 라이트 모드 헤더와 푸터에서 붙여 넣은 썸네일처럼 보임([`landing-mobile-top.png`](images/design-audit/landing-mobile-top.png)).
- 수정안: 투명 배경 SVG 워드마크나 심볼로 교체. 난이도: 중간(에셋 작업).

### M5. 랜딩·로그인·대시보드가 서로 다른 제품처럼 보임 🖼📄
- 랜딩은 밝은 zinc/slate, 대시보드 쪽(`app/dashboard/page.tsx`, `history-sidebar.tsx`, `analysis-cards.tsx`, `navbar.tsx`, `purchase-approval-modal.tsx`)은 하드코딩한 어두운 색 6가지(`#0e1016` `#13141a` `#16171e` `#111318` `#0b1220` `#020617`)를 쓰는 다크 고정, 로그인은 영어. `globals.css`에는 색 토큰이 배경·전경 2개뿐임.
- 수정안: `@theme`에 표면·텍스트·브랜드·테두리 토큰을 정의하고 세 화면이 같은 토큰을 쓰게 함.

### M6. 로그인 화면만 영어 + 손글씨 폰트 🖼
- "DASHBOARD ACCESS / Sign in to continue / Continue with Google to Dashboard", 뒤로가기 버튼이 `<- Back`(텍스트 화살표). 약관 링크가 없는데 "Terms and Privacy Policy" 문구가 있음.
- 수정안: 한국어로 통일("Google로 계속하기"), 화살표는 아이콘으로, 약관 문구는 실제 링크가 생길 때까지 삭제.

---

## 🟢 낮음: 다듬기

| # | 문제 | 근거 | 수정안 |
|---|---|---|---|
| L1 | 모바일에서 헤더 "시작하기" 버튼 글자가 "시작하/기"로 줄바꿈됨 | 🖼 [`landing-mobile-top.png`](images/design-audit/landing-mobile-top.png) | `whitespace-nowrap`, 모바일에서는 테마 토글을 숨기거나 축소 |
| L2 | 한글이 단어 중간에서 끊김("하/면", "최선/의", "되나/요?") | 🖼 모바일 캡처 | 전역에 `word-break: keep-all` |
| L3 | 헤드라인 `whitespace-nowrap` 때문에 390px에서 글자 폭 383px가 좌우 여백(`px-6`)을 넘어 화면 끝에 닿음 | 🖼 측정값, [`landing-mobile-top.png`](images/design-audit/landing-mobile-top.png) | nowrap 제거, H3에서 한국어 헤드라인으로 바꿀 때 함께 처리 |
| L4 | 테마 기본값은 다크인데 서버 렌더는 라이트 → 첫 로드에 깜빡임 | 📄 `theme-toggle.tsx`, `layout.tsx` | `<head>`에 테마 인라인 스크립트 추가 또는 next-themes 사용 |
| L5 | 동작하지 않는 마이크 버튼 | 📄 `prompt-area.tsx` | 기능이 생길 때까지 제거 |
| L6 | 상품 이미지가 없을 때 직접 그린 신발 SVG가 표시됨. 축구화 도메인에는 맞지만 선이 투박해 다른 아이콘과 톤이 다름 | 📄 `analysis-cards.tsx` | 이미지 없음 상태를 회색 박스 + "이미지 없음" 문구 정도로 단순화 |
| L7 | `© 2025`, 메뉴 "문의"가 CTA 배너로 연결됨 | 🖼 | 연도 갱신, 실제 문의 수단을 연결하거나 메뉴 삭제 |
| L8 | 기능 카드 제목 `text-sm`이 본문과 크기 차이가 거의 없어 위계가 약함 | 🖼 | 제목 크기 한 단계 올리고 본문 색 대비 강화 |
| L9 | 대시보드가 ChatGPT 화면을 그대로 닮음: 가운데 질문 제목 + 알약 추천 칩 + 그라데이션 봇 아바타 + 타이핑 커서 + 하단 고지 "Buyer Agent는 실수를 할 수 있습니다. 중요한 정보는 재차 확인하세요."(ChatGPT 고지 문구와 거의 같음) | 📄 `app/dashboard/page.tsx` | 축구화 맥락 요소(브랜드·지면·사이즈 빠른 선택, 최근 비교한 상품)로 차별화하고 고지는 서비스에 맞게 다시 씀. 렌더 확인 필요 |
| L10 | 테마 토글이 이모지(🌤️ 🌙)이고 다른 아이콘(lucide·직접 그린 SVG)과 섞임. 뒤로가기 화살표는 텍스트 `<-` | 🖼 `components/main/theme-toggle.tsx`, `back-button.tsx` | 아이콘 세트를 하나로 통일 |

---

## 추천 수정 순서
1. **기초 정리(반나절)**: H3 폰트·lang, L2 keep-all, L1·L3 모바일 줄바꿈, H1 오로라 제거와 히어로 높이 조정.
2. **색 정리(반나절)**: H2 그라데이션 제거, 브랜드 색 1개 지정, M5 색 토큰, M3 라운드 토큰.
3. **카피(1일)**: H4, M6. 축구화 도메인과 실제 기능(조건 추출 → 판매처 비교 → 비교 분석) 기준으로 다시 쓰고, README 실험 수치를 근거로 사용.
4. **구조(1~2일)**: M1·M2를 실제 제품 화면 중심으로 재구성, M4 로고 교체.
5. **대시보드**: 로그인 상태로 캡처한 뒤 L9 별도 점검.

## 첨부 캡처
- [landing-desktop-light.png](images/design-audit/landing-desktop-light.png)
- [landing-desktop-dark.png](images/design-audit/landing-desktop-dark.png)
- [landing-mobile-light.png](images/design-audit/landing-mobile-light.png)
- [landing-mobile-dark.png](images/design-audit/landing-mobile-dark.png)
- [landing-mobile-top.png](images/design-audit/landing-mobile-top.png)
- [auth-desktop-light.png](images/design-audit/auth-desktop-light.png)
- [auth-desktop-dark.png](images/design-audit/auth-desktop-dark.png)
- [auth-mobile-light.png](images/design-audit/auth-mobile-light.png)
- [auth-mobile-dark.png](images/design-audit/auth-mobile-dark.png)
