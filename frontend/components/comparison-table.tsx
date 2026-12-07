import { ExternalLink } from "lucide-react";
import ProductThumbnail from "@/components/product-thumbnail";
import { rankByPrice } from "@/lib/price-comparison";

export type ComparisonItem = {
  name: string;
  seller?: string | null;
  price?: string | null;
  size?: string | null;
  features: string[];
  image?: string | null;
  url?: string | null;
};

// 컨테이너 쿼리 상자는 내용 너비를 부모에 전하지 않는다: 부모가 너비를 정해 줘야 한다(내용에 맞춰 줄어드는 상자 안에서는 0으로 접힘).
// 표 너비 672px(@2xl) 이상: 상품(64px 썸네일 포함), 판매처, 사이즈, 가격, 링크 5열.
// 그보다 좁으면 2×2(상품|가격, 48px 썸네일·판매처·사이즈|링크): 상품명이 가격 옆을 모두 쓰게 썸네일은 둘째 줄에 둔다
const ROW_GRID =
  "grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1.5 @2xl:grid-cols-[minmax(0,1fr)_7rem_4rem_7rem_7.5rem] @2xl:items-center";

export default function ComparisonTable({ items }: { items: ComparisonItem[] }) {
  if (items.length === 0) return null;
  const rows = rankByPrice(items);
  // 이미지가 하나라도 있으면 모든 줄에 썸네일 칸을 둬서 상품명 위치를 맞춘다
  const showThumbs = items.some((item) => Boolean(item.image));

  return (
    <div className="@container w-full overflow-hidden rounded-card border border-ink/[0.08] bg-surface-1 text-left">
      <div aria-hidden="true" className={`${ROW_GRID} hidden border-b border-ink/[0.08] px-4 py-2 text-xs text-slate-600 @2xl:grid dark:text-slate-400`}>
        <span>상품</span>
        <span>판매처</span>
        <span>사이즈</span>
        <span className="text-right">가격</span>
        <span />
      </div>

      <ul aria-label="가격 비교" className="divide-y divide-ink/[0.06]">
        {rows.map(({ item, price, isLowest }, idx) => (
          <li
            key={`${item.seller ?? ""}-${item.name}-${idx}`}
            data-lowest={isLowest || undefined}
            className={`${ROW_GRID} px-4 py-3`}
          >
            <div className="flex min-w-0 items-center gap-3 @2xl:order-1">
              {showThumbs ? <ProductThumbnail src={item.image} variant="wide" /> : null}
              <div className="min-w-0">
                <p className="text-sm font-semibold leading-snug text-ink">{item.name}</p>
                {item.features.length > 0 ? (
                  <p className="mt-0.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                    {item.features.join(", ")}
                  </p>
                ) : null}
              </div>
            </div>

            <div className="text-right @2xl:order-4">
              {price !== null ? (
                <>
                  <p
                    className={
                      isLowest
                        ? "text-[15px] font-bold tabular-nums text-brand-strong dark:text-brand-bright"
                        : "text-[15px] font-semibold tabular-nums text-ink"
                    }
                  >
                    {item.price}
                  </p>
                  {isLowest ? (
                    <p className="text-xs font-semibold text-brand-strong dark:text-brand-bright">최저가</p>
                  ) : null}
                </>
              ) : (
                <p className="text-xs text-slate-600 dark:text-slate-400">가격 정보 없음</p>
              )}
            </div>

            <div className="flex items-center gap-3 text-xs text-slate-600 @2xl:hidden dark:text-slate-400">
              {showThumbs ? <ProductThumbnail src={item.image} variant="narrow" /> : null}
              {item.seller ? <span>{item.seller}</span> : null}
              {item.size ? <span>{item.size}</span> : null}
            </div>
            <span className="hidden text-sm text-slate-700 @2xl:order-2 @2xl:block dark:text-slate-300">
              {item.seller}
            </span>
            <span className="hidden text-sm text-slate-700 @2xl:order-3 @2xl:block dark:text-slate-300">
              {item.size}
            </span>

            <div className="text-right @2xl:order-5">
              {item.url ? (
                <a
                  href={item.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={`${item.seller ?? "판매처"}에서 ${item.name} 보기 (새 창)`}
                  className="inline-flex items-center gap-1 rounded text-xs font-medium text-brand-strong underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand dark:text-brand-bright"
                >
                  판매처에서 보기
                  <ExternalLink className="size-3.5" aria-hidden="true" />
                </a>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
