// 대화창에 보여 줄 문구를 만든다. 내부 정보(주소·서버 이름·영어 원문)는 화면에 내보내지 않는다.

export type ChatFailure =
  | { kind: "network" }
  | { kind: "http"; status: number }
  | { kind: "agent" }
  | { kind: "incomplete" }
  | { kind: "aborted" };

const SERVER_UNAVAILABLE_STATUSES = new Set([502, 503, 504]);
const SERVER_UNAVAILABLE = "서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.";
const LOGIN_REQUIRED = "로그인이 만료됐어요. 다시 로그인한 뒤 보내 주세요.";
const TOO_MANY_REQUESTS = "짧은 시간에 요청이 많았어요. 1분쯤 뒤에 다시 보내 주세요.";
const AGENT_FAILED = "답변을 만드는 중 문제가 생겼어요. 질문을 조금 바꿔서 다시 보내 보세요.";

export function getChatErrorMessage(failure: ChatFailure): string {
  switch (failure.kind) {
    case "aborted":
      return "요청이 취소되었습니다.";
    case "incomplete":
      return "답변이 중간에 끊겼어요. 다시 보내 주세요.";
    case "network":
      return SERVER_UNAVAILABLE;
    case "http":
      if (failure.status === 401) return LOGIN_REQUIRED;
      if (failure.status === 429) return TOO_MANY_REQUESTS;
      return SERVER_UNAVAILABLE_STATUSES.has(failure.status) ? SERVER_UNAVAILABLE : AGENT_FAILED;
    case "agent":
      return AGENT_FAILED;
  }
}

// 사이드바 미리보기용: 마크다운 기호를 지우고 한 줄로 만든다.
export function stripMarkdown(markdown: string): string {
  return markdown
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/`([^`]*)`/g, "$1")
    // `*` 강조는 한글 조사가 바로 붙어도(**굵게**를) 지우고, `_` 강조는 단어 경계에서만 지운다 (CommonMark와 같음)
    .replace(/\*\*(?=\S)(.+?)(?<=\S)\*\*/g, "$1")
    .replace(/\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*/g, "$1")
    .replace(/(^|[^\p{L}\p{N}_])__(?=\S)(.+?)(?<=\S)__(?=[^\p{L}\p{N}_]|$)/gu, "$1$2")
    .replace(/(^|[^\p{L}\p{N}_])_(?=\S)([^_\n]+?)(?<=\S)_(?=[^\p{L}\p{N}_]|$)/gu, "$1$2")
    .replace(/^\s{0,3}#{1,6}\s+/gm, "")
    .replace(/^\s*(?:[-*+]|\d+\.)\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

export type PreviewMessage = {
  role: "user" | "assistant";
  content: string;
  pending?: boolean;
};

// 저장된 기록을 불러올 때: 새로고침 전에 대기 중이던 답변은 요청이 이미 사라졌으므로 끊긴 오류로 정리한다.
export function settleInterruptedMessages<
  T extends {
    role: "user" | "assistant";
    content: string;
    pending?: boolean;
    error?: boolean;
    progressSteps?: unknown[] | null;
  },
>(messages: T[]): T[] {
  if (!messages.some((message) => message.role === "assistant" && message.pending)) {
    return messages;
  }
  return messages.map((message) =>
    message.role === "assistant" && message.pending
      ? {
          ...message,
          content: typeof message.content === "string" && message.content.trim() ? message.content : getChatErrorMessage({ kind: "incomplete" }),
          pending: false,
          error: true,
          progressSteps: null,
        }
      : message,
  );
}

export function getConversationPreview(messages: PreviewMessage[]): string {
  const last = messages[messages.length - 1];
  if (last?.role === "assistant" && last.pending) {
    return "답변을 준비하고 있어요";
  }
  const latestAssistant = [...messages]
    .reverse()
    .find((message) => message.role === "assistant" && message.content.trim().length > 0);
  if (!latestAssistant) {
    return "대화를 시작해보세요";
  }
  return stripMarkdown(latestAssistant.content);
}
