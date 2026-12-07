// 결과 비교표의 가격 읽기·최저가·정렬과 빈 화면 조건 문장 (docs/specs/design-deai-round2.md)

/**
 * 가격 문자열의 첫 숫자 덩어리(쉼표 포함)를 원 단위 정수로 읽는다.
 * 범위("99,000원~129,000원")는 앞 값을 쓴다. 숫자가 없거나 0 이하이면 null.
 */
export function parsePrice(raw: string | null | undefined): number | null {
  const match = raw?.match(/\d[\d,]*/);
  if (!match) return null;
  const amount = Number(match[0].replace(/,/g, ""));
  return amount > 0 ? amount : null;
}

export type RankedRow<T> = { item: T; price: number | null; isLowest: boolean };

/**
 * 가격 오름차순으로 정렬한다. 가격을 읽을 수 없는 줄은 원래 순서대로 맨 뒤에 둔다.
 * 읽을 수 있는 가격이 2개 이상일 때만 가장 낮은 가격의 줄(같으면 모두)을 최저가로 표시한다.
 */
export function rankByPrice<T extends { price?: string | null }>(items: T[]): RankedRow<T>[] {
  const rows = items.map((item, index) => ({ item, index, price: parsePrice(item.price) }));
  const priced = rows.filter((r) => r.price !== null).sort((a, b) => a.price! - b.price! || a.index - b.index);
  const unpriced = rows.filter((r) => r.price === null);
  const lowest = priced.length >= 2 ? priced[0].price : null;
  return [...priced, ...unpriced].map(({ item, price }) => ({
    item,
    price,
    isLowest: lowest !== null && price === lowest,
  }));
}

export type QuickConditions = {
  brand?: string | null;
  budget?: string | null;
  surface?: string | null;
};

/** 고른 조건만 브랜드 → 예산 → 지면 순서로 이어 문장을 만든다. 고른 게 없으면 null. */
export function buildConditionPrompt(conditions: QuickConditions): string | null {
  const parts = [conditions.brand, conditions.budget, conditions.surface].filter(
    (value): value is string => Boolean(value),
  );
  if (parts.length === 0) return null;
  return `${parts.join(" ")} 축구화 추천해줘`;
}
