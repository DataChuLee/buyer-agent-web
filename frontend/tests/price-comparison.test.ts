import assert from "node:assert/strict";

import { buildConditionPrompt, parsePrice, rankByPrice } from "../lib/price-comparison.ts";

function testParsePrice() {
  assert.equal(parsePrice("119,000원"), 119000);
  assert.equal(parsePrice("99000"), 99000);
  assert.equal(parsePrice("₩99,000"), 99000);
  assert.equal(parsePrice("99,000원~"), 99000);
  assert.equal(parsePrice(null), null);
  assert.equal(parsePrice(undefined), null);
  assert.equal(parsePrice(""), null);
  assert.equal(parsePrice("가격 문의"), null);
  // 범위는 앞 값, 0원은 가격 없음
  assert.equal(parsePrice("99,000원~129,000원"), 99000);
  assert.equal(parsePrice("0원"), null);
}

const row = (name: string, price: string | null) => ({ name, price });

function testRankSingleLowest() {
  const ranked = rankByPrice([row("a", "119,000원"), row("b", "109,000원"), row("c", "99,000원")]);
  assert.deepEqual(
    ranked.map((r) => [r.item.name, r.isLowest]),
    [["c", true], ["b", false], ["a", false]],
  );
}

function testRankTiedLowest() {
  const ranked = rankByPrice([row("a", "99,000원"), row("b", "99,000원"), row("c", "109,000원")]);
  assert.deepEqual(
    ranked.map((r) => [r.item.name, r.isLowest]),
    [["a", true], ["b", true], ["c", false]],
  );
}

function testRankNeedsTwoPrices() {
  const one = rankByPrice([row("a", "99,000원"), row("b", null), row("c", "가격 문의")]);
  assert.ok(one.every((r) => !r.isLowest));
  assert.deepEqual(rankByPrice([]), []);
}

function testRankUnpricedLastInOriginalOrder() {
  const ranked = rankByPrice([
    row("x", null),
    row("a", "120,000원"),
    row("y", "가격 문의"),
    row("b", "100,000원"),
  ]);
  assert.deepEqual(
    ranked.map((r) => [r.item.name, r.price]),
    [["b", 100000], ["a", 120000], ["x", null], ["y", null]],
  );
}

function testConditionPrompt() {
  assert.equal(
    buildConditionPrompt({ brand: "나이키", budget: "10만원대", surface: "FG" }),
    "나이키 10만원대 FG 축구화 추천해줘",
  );
  // 고른 순서와 무관하게 브랜드 → 예산 → 지면 순서다
  assert.equal(buildConditionPrompt({ surface: "FG", brand: "나이키" }), "나이키 FG 축구화 추천해줘");
  assert.equal(buildConditionPrompt({ brand: "나이키" }), "나이키 축구화 추천해줘");
  assert.equal(buildConditionPrompt({ surface: "FG" }), "FG 축구화 추천해줘");
  assert.equal(buildConditionPrompt({ budget: "20만원 이하" }), "20만원 이하 축구화 추천해줘");
  assert.equal(buildConditionPrompt({}), null);
  assert.equal(buildConditionPrompt({ brand: null, budget: null, surface: null }), null);
}

testParsePrice();
testRankSingleLowest();
testRankTiedLowest();
testRankNeedsTwoPrices();
testRankUnpricedLastInOriginalOrder();
testConditionPrompt();
console.log("price-comparison tests passed");
