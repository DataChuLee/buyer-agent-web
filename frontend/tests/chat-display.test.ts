import assert from "node:assert/strict";

import {
  getChatErrorMessage,
  getConversationPreview,
  settleInterruptedMessages,
  stripMarkdown,
} from "../lib/chat-display.ts";

const SERVER = "서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.";
const AGENT = "답변을 만드는 중 문제가 생겼어요. 질문을 조금 바꿔서 다시 보내 보세요.";
const CUT = "답변이 중간에 끊겼어요. 다시 보내 주세요.";
const ABORTED = "요청이 취소되었습니다.";

function testErrorMessages() {
  assert.equal(getChatErrorMessage({ kind: "network" }), SERVER);
  assert.equal(getChatErrorMessage({ kind: "http", status: 502 }), SERVER);
  assert.equal(getChatErrorMessage({ kind: "http", status: 503 }), SERVER);
  assert.equal(getChatErrorMessage({ kind: "http", status: 504 }), SERVER);
  assert.equal(
    getChatErrorMessage({ kind: "http", status: 401 }),
    "로그인이 만료됐어요. 다시 로그인한 뒤 보내 주세요.",
  );
  assert.equal(getChatErrorMessage({ kind: "http", status: 500 }), AGENT);
  assert.equal(getChatErrorMessage({ kind: "http", status: 400 }), AGENT);
  assert.equal(getChatErrorMessage({ kind: "agent" }), AGENT);
  assert.equal(getChatErrorMessage({ kind: "incomplete" }), CUT);
  assert.equal(getChatErrorMessage({ kind: "aborted" }), ABORTED);
}

function testStripMarkdown() {
  const preview = stripMarkdown("**굵게** [링크](https://example.com) `코드`");
  assert.equal(preview, "굵게 링크 코드");
  assert.equal(stripMarkdown("## 제목\n- 첫째\n* 둘째\n1. 셋째"), "제목 첫째 둘째 셋째");
  assert.equal(stripMarkdown("**굵게**를 *기울임*으로, __밑줄 굵게__ _기울임_ 확인"), "굵게를 기울임으로, 밑줄 굵게 기울임 확인");
  assert.equal(stripMarkdown("FG/MG 겸용, 10만원대"), "FG/MG 겸용, 10만원대");
  assert.equal(stripMarkdown("   "), "");
  // 마크다운이 아닌 밑줄·별표·숫자는 그대로 둔다
  assert.equal(stripMarkdown("한국어_단어_이다"), "한국어_단어_이다");
  assert.equal(stripMarkdown("snake_case_name, a__b__c, product_search 결과"), "snake_case_name, a__b__c, product_search 결과");
  assert.equal(stripMarkdown("2 * 3 * 4"), "2 * 3 * 4");
  assert.equal(stripMarkdown("10.5mm 10_000원 C++"), "10.5mm 10_000원 C++");
}

function testConversationPreview() {
  assert.equal(getConversationPreview([]), "대화를 시작해보세요");
  assert.equal(
    getConversationPreview([{ role: "user", content: "추천해줘" }]),
    "대화를 시작해보세요",
  );
  assert.equal(
    getConversationPreview([
      { role: "user", content: "추천해줘" },
      { role: "assistant", content: "**머큐리얼** 추천" },
    ]),
    "머큐리얼 추천",
  );
  assert.equal(
    getConversationPreview([
      { role: "user", content: "추천해줘" },
      { role: "assistant", content: "이전 답변" },
      { role: "user", content: "더 싼 거" },
      { role: "assistant", content: "", pending: true },
    ]),
    "답변을 준비하고 있어요",
  );
}

function testSettleInterruptedMessages() {
  // 새로고침 전에 대기 중이던 답변은 끊긴 오류로 정리한다 (요청은 이미 사라졌다)
  const steps = [{ id: "s1", status: "in-progress" }];
  const settled = settleInterruptedMessages([
    { id: "u1", role: "user", content: "추천해줘" },
    { id: "a1", role: "assistant", content: "", pending: true, progressSteps: steps, options: null },
  ]);
  assert.deepEqual(settled[0], { id: "u1", role: "user", content: "추천해줘" });
  assert.deepEqual(settled[1], {
    id: "a1",
    role: "assistant",
    content: CUT,
    pending: false,
    error: true,
    progressSteps: null,
    options: null,
  });

  // 스트리밍 중 받은 글자가 있으면 내용은 그대로 두고 오류 표시만 한다
  const partial = settleInterruptedMessages<{ role: "assistant"; content: string; pending?: boolean; error?: boolean }>([
    { role: "assistant", content: "머큐리얼은", pending: true },
  ]);
  assert.equal(partial[0].content, "머큐리얼은");
  assert.equal(partial[0].pending, false);
  assert.equal(partial[0].error, true);

  // 대기 중인 메시지가 없으면 같은 배열을 돌려준다
  const done = [{ role: "assistant" as const, content: "끝난 답변" }];
  assert.equal(settleInterruptedMessages(done), done);
}

testErrorMessages();
testStripMarkdown();
testConversationPreview();
testSettleInterruptedMessages();
console.log("chat-display tests passed");
