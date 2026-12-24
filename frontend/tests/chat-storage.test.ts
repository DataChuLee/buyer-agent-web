import assert from "node:assert/strict";

import { getChatErrorMessage } from "../lib/chat-display.ts";
import { withoutShippingInfo } from "../lib/chat-storage.ts";

const user = (content: string) => ({ role: "user" as const, content });
const assistant = (extra: object) => ({ role: "assistant" as const, content: "답변", ...extra });

const original = [
  {
    title: "나이키 축구화 추천해줘",
    messages: [
      user("나이키 축구화 추천해줘"),
      assistant({ activeAgent: "product_search" }),
      user("2번 구매할게 260, 홍길동 테헤란로 1 101동"),
      assistant({ activeAgent: "purchase_prepare", purchaseStatus: "awaiting_purchase_info" }),
      user("홍길동"),
      assistant({ error: true }),
      user("홍길동이요"),
      assistant({ activeAgent: "purchase_prepare", purchaseStatus: "ready_for_checkout", checkoutSession: { shipping_info: { phone: "1" } } }),
      user("101동 303호 김철수로 바꿔줘"),
      assistant({ activeAgent: null }),
      user("아디다스도 추천해줘"),
      assistant({ activeAgent: "product_search" }),
    ],
  },
  { title: "010-1234-5678로 보내줘", messages: [user("010-1234-5678로 보내줘")] },
  {
    title: "2번 구매할게 홍길동",
    messages: [user("2번 구매할게 홍길동"), assistant({ activeAgent: "purchase_prepare" })],
  },
];
original.push({
  title: "2번 주문할게 홍길동",
  messages: [user("2번 주문할게 홍길동"), assistant({ status: "pending" })],
});
const before = JSON.stringify(original);
const stored = withoutShippingInfo(original);
const [purchase] = stored;
const saved = JSON.stringify(stored);

assert.ok(!saved.includes("홍길동"));
assert.ok(!saved.includes("김철수") && !saved.includes("테헤란로"));
assert.ok(!saved.includes("010-1234"));
assert.ok(!saved.includes("shipping_info"));
assert.equal(purchase.messages[0].content, "나이키 축구화 추천해줘");
assert.ok(saved.includes("아디다스도 추천해줘"));
assert.equal(JSON.stringify(original), before, "화면에 쓰는 원본은 바뀌지 않는다");
assert.match(getChatErrorMessage({ kind: "http", status: 429 }), /1분/);

console.log("chat-storage tests passed");
