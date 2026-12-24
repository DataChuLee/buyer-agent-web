// 브라우저 저장소에 넣을 대화에서 배송 정보를 뺀다. 화면에 떠 있는 대화는 바꾸지 않는다.

const REDACTED = "[배송 정보는 저장하지 않아요]";
const PHONE = /\d{2,4}-?\d{3,4}-?\d{4}/;
const SHIPPING_WORDS = /주소|배송지|받는|수령인/;
const PURCHASE_WORDS = /구매|구입|주문|살게|살래/;
const PURCHASE_AGENT = "purchase_prepare";
const SEARCH_AGENTS = ["product_search", "seller_search", "product_analysis"];

type StoredMessage = {
  role: "user" | "assistant";
  content: string;
  activeAgent?: string | null;
  purchaseStatus?: string | null;
  checkoutSession?: unknown;
};

function hasShippingInfo(text: string): boolean {
  return PHONE.test(text) || SHIPPING_WORDS.test(text);
}

export function withoutShippingInfo<M extends StoredMessage, C extends { title: string; messages: M[] }>(
  conversations: C[],
): C[] {
  return conversations.map((conversation) => {
    // 이름·주소만 적은 답은 형태로 알 수 없다. 구매를 시작한 뒤에는 검색·분석 답변을 받은 질문만 남긴다
    let purchaseStarted = false;
    const messages = conversation.messages.map((message, index, all) => {
      if (message.role === "assistant") {
        purchaseStarted ||= message.activeAgent === PURCHASE_AGENT || Boolean(message.purchaseStatus);
        return message.checkoutSession ? { ...message, checkoutSession: null } : message;
      }
      const reply = all[index + 1]?.role === "assistant" ? all[index + 1] : undefined;
      const answeredByPurchase = reply?.activeAgent === PURCHASE_AGENT;
      const answeredBySearch = SEARCH_AGENTS.includes(reply?.activeAgent ?? "");
      // 답변을 기다리는 중이거나 오류로 끝나면 어느 에이전트가 처리했는지 아직 모른다
      const mayBePurchase = purchaseStarted || PURCHASE_WORDS.test(message.content);
      return hasShippingInfo(message.content) || answeredByPurchase || (mayBePurchase && !answeredBySearch)
        ? { ...message, content: REDACTED }
        : message;
    });
    // 제목은 첫 질문에서 만들어진다
    const titleRedacted = hasShippingInfo(conversation.title) || messages[0]?.content === REDACTED;
    return { ...conversation, title: titleRedacted ? "구매 대화" : conversation.title, messages };
  });
}
