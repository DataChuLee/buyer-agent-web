# 화면 후속 4건 SPEC
> 상태: 승인됨 (2026-12-06, 소유자가 채팅에서 계획 승인 = SPEC 승인)
> 이슈: #26

`backend/TODO.md`에 남은 화면 항목 4건을 한 PR로 정리한다. 모두 #19·#20·#24 리뷰에서 범위 밖으로 미룬 것이다.

## 왜 (문제)
1. **새로고침하면 "진행 중"이 남는다.** 대시보드는 대화 기록을 localStorage에 저장할 때 답변 대기 중인 assistant 메시지(`pending: true`, `progressSteps`)도 그대로 저장한다. 다시 불러올 때 이 값을 정리하지 않는다. 그런데 새로고침하면 진행 중이던 요청은 이미 사라졌으므로 진행 표시가 계속 남는다.
2. **다크 모드 명암비가 낮다.** 어두운 배경 위 `dark:text-slate-500/600` 글자가 약 2.1~4.0:1이다(기준 4.5:1). 사이드바 시각·미리보기, "최근 대화", 개수 배지, 선택지 설명, 이메일, "불러오는 중..." 등이 해당한다.
3. **로고 후속.** iOS 홈 화면 아이콘(`apple-icon`)이 없다. 로고 링크 4곳은 키보드 포커스 표시를 브라우저 기본값에 맡긴다.
4. **랜딩 실험 절에서 '재'가 겹친다.** 소제목 "개선 전후 재측정" 바로 아래 문장이 "다시 재 보니"로 시작한다.

## 무엇을 (요구사항)
| # | 바꾸는 것 | 파일 |
|---|---|---|
| 1 | 기록을 불러올 때 `pending`인 assistant 메시지를 `pending: false`, `error: true`, `progressSteps: null`로 바꾼다. 내용이 비었으면 "답변이 중간에 끊겼어요. 다시 보내 주세요."로 채우고, 내용이 있으면 그대로 둔다 (`settleInterruptedMessages`) | `lib/chat-display.ts`, `app/dashboard/page.tsx` |
| 2 | 어두운 배경 위 `dark:text-slate-500/600`을 `dark:text-slate-400`으로, 진행 단계의 완료 글자를 `dark:text-ink/45`에서 `/50`으로 올린다. 흰 버튼 위 `dark:text-slate-500`(판매처 버튼 안 가격·아이콘, 4.76:1)과 라이트 값은 그대로 둔다 | `history-sidebar.tsx`, `navbar.tsx`, `requirement-choices.tsx`, `analysis-cards.tsx`, `purchase-approval-modal.tsx`, `agent-progress.tsx`, `app/dashboard/page.tsx` |
| 3 | `app/apple-icon.png`(180×180, 흰 배경에 여백 있는 로고)를 추가한다. iOS가 투명 영역을 검게 칠하므로 흰 배경을 쓴다. 로고 링크 4곳(랜딩 헤더·푸터, 로그인, 사이드바)에 `focus-visible` 초록 링을 더한다 | `app/apple-icon.png`, `app/page.tsx`, `app/auth/page.tsx`, `history-sidebar.tsx` |
| 4 | "개선 후 같은 질문으로 다시 재 보니, …"를 "개선 후 같은 질문을 다시 넣어 보니, …"로 바꾼다 | `app/page.tsx`, `docs/specs/landing-copy.md` |

## 인수조건 (테스트로 옮겨질 문장)
- [ ] `settleInterruptedMessages`: 대기 중이던 assistant 메시지만 끊긴 오류로 바뀌고, 다른 메시지·필드는 그대로다. 내용이 있으면 내용을 지키고, 대기 중인 메시지가 없으면 같은 배열을 돌려준다 (`node tests/chat-display.test.ts`)
- [ ] 대기 중인 대화를 저장해 두고 `/dashboard`를 새로고침하면 진행 표시·"진행 중"이 없고, 끊긴 오류 문구가 보이며, 사이드바 미리보기도 "답변을 준비하고 있어요"가 아니다. localStorage에도 `pending: true`가 남지 않는다
- [ ] 다크 대시보드 10개 화면의 글자 명암비 최솟값이 4.5:1 이상이고, 라이트는 기존 값(4.65:1 이상)을 유지한다
- [ ] Tab으로 랜딩·로그인·사이드바 로고 링크에 포커스를 주면 링이 보인다 (다크·라이트)
- [ ] `head`에 `apple-touch-icon` 링크가 있고 응답이 200, 이미지가 180×180이다
- [ ] 랜딩에 "개선 후 같은 질문을 다시 넣어 보니"가 보이고 "다시 재 보니"는 없다
- [ ] 콘솔 오류 0개, `npx eslint` 오류 0개(기존 경고 1개 허용), `npm run build` 성공, 수정 전후 캡처를 PR에 첨부한다

## 범위 밖
- `backend/TODO.md`의 하네스·백엔드 항목
- 진행 중인 요청을 새로고침 뒤 이어 받는 기능 (요청은 이미 끊겼으므로 오류로 정리만 한다)
- `brand-logo.tsx`와 `icon.svg` 그림 이중화 정리
