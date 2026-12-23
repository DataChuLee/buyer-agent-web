import Link from "next/link";
import Hero from "@/components/main/hero";
import ThemeToggle from "@/components/main/theme-toggle";
import BrandLogo from "@/components/brand-logo";
import ComparisonTable, { type ComparisonItem } from "@/components/comparison-table";

const features = [
  {
    title: "빠진 조건은 먼저 물어봐요",
    description: "브랜드, 예산, 지면(FG·AG·TF) 중 빠진 게 있으면 추천 전에 확인해요.",
  },
  {
    title: "판매처 4곳 가격을 한 번에",
    description: "같은 모델을 판매처마다 찾아 가격과 구매 링크를 나란히 보여줘요.",
  },
  {
    title: "왜 추천했는지 알려줘요",
    description: "판매처에서 모은 상품 정보로 비교하고, 대화에서 말한 취향은 다음 추천에도 반영해요.",
  },
];

// 히어로 예시 화면 데이터: 실제 판매처 가격이 아니다 (화면에 "예시 화면"으로 표시)
const exampleRows: ComparisonItem[] = [
  { name: "나이키 팬텀 GX 2 아카데미 FG", seller: "크레이지11", price: "119,000원", size: "260", features: ["넓은 발볼에 맞는 편"] },
  { name: "나이키 머큐리얼 베이퍼 16 아카데미 FG", seller: "사커붐", price: "109,000원", size: "260", features: ["가벼운 스피드형"] },
  { name: "나이키 티엠포 레전드 10 아카데미 FG", seller: "레드사커", price: "99,000원", size: "260", features: ["부드러운 터치감"] },
];

const results = [
  {
    label: "평균 답변 시간",
    note: "짧을수록 좋아요",
    max: 680,
    rows: [
      { name: "Buyer Agent", value: 201, text: "201초", ours: true },
      { name: "ChatGPT Agent", value: 680, text: "680초", ours: false },
    ],
  },
  {
    label: "조건 정확도",
    note: "높을수록 좋아요",
    max: 100,
    rows: [
      { name: "Buyer Agent", value: 96.83, text: "96.83%", ours: true },
      { name: "ChatGPT Agent", value: 88.89, text: "88.89%", ours: false },
    ],
  },
];

export default function Home() {
  return (
    <main className="bg-neutral-50 dark:bg-background">
      {/* ── Fixed Navbar ── */}
      <header className="fixed left-0 top-0 z-50 w-full border-b border-slate-200/60 bg-white/80 backdrop-blur-md dark:border-white/10 dark:bg-background/80">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 md:px-6 lg:px-8">
          <Link href="/" aria-label="BuyerAgent 홈" className="inline-flex items-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-transparent transition hover:opacity-80">
            <BrandLogo className="h-9 w-9" />
          </Link>

          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Link
              href="/dashboard"
              className="whitespace-nowrap rounded-control bg-brand px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-strong"
            >
              시작하기
            </Link>
          </div>
        </div>
      </header>

      {/* ── Hero ── */}
      <Hero className="pt-16">
        <div className="mx-auto grid w-full max-w-6xl items-center gap-12 px-6 py-16 md:px-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-16">
          <div>
            <h1 className="text-4xl font-bold leading-tight tracking-tight text-slate-900 sm:text-5xl dark:text-white">
              나이키 10만원대 FG,
              <br />
              어디가 제일 쌀까?
            </h1>
            <p className="mt-6 max-w-md text-base leading-relaxed text-slate-600 sm:text-lg dark:text-slate-300">
              찾는 축구화를 말하면 판매처 4곳의 가격을 모아 비교해요.
            </p>
            <Link
              href="/dashboard"
              className="mt-8 inline-block rounded-control bg-brand px-7 py-3 text-sm font-semibold text-white transition hover:bg-brand-strong"
            >
              축구화 찾기 시작
            </Link>
          </div>

          <figure className="min-w-0">
            <p className="mb-3 ml-auto w-fit max-w-[85%] rounded-card rounded-br-md bg-ink/[0.08] px-4 py-2.5 text-sm text-ink">
              나이키 10만원대 FG 축구화 추천해주고, 판매처 찾아서 비교해줘
            </p>
            <ComparisonTable items={exampleRows} />
            <figcaption className="mt-2 text-xs text-slate-600 dark:text-slate-400">
              예시 화면이에요. 실제 가격과 다를 수 있어요.
            </figcaption>
          </figure>
        </div>
      </Hero>

      {/* ── Features ── */}
      <section id="features" className="mx-auto max-w-6xl px-6 py-20 md:px-8">
        <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl dark:text-white">하는 일</h2>
        <div className="mt-10 grid gap-10 md:grid-cols-3">
          {features.map((feature) => (
            <div key={feature.title}>
              <h3 className="text-lg font-semibold text-slate-900 dark:text-white">{feature.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">{feature.description}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ── Results ── */}
      <section id="results" className="bg-slate-900 py-20 dark:bg-surface-1">
        <div className="mx-auto max-w-3xl px-6 md:px-8">
          <h2 className="text-balance text-2xl font-bold tracking-tight text-white sm:text-3xl">
            ChatGPT Agent와 비교한 결과
          </h2>
          <p className="mt-3 text-slate-400">
            석사 논문 실험에서 같은 축구화 구매 질문을 Buyer{"\u00a0"}Agent와 ChatGPT{"\u00a0"}Agent에 줬어요.
          </p>

          <div className="mt-10 space-y-10">
            {results.map((result) => (
              <div key={result.label}>
                <h3 className="flex items-baseline gap-2 text-sm font-semibold text-white">
                  {result.label}
                  <span className="text-xs font-normal text-slate-400">{result.note}</span>
                </h3>
                <dl className="mt-4 space-y-3">
                  {result.rows.map((row) => (
                    <div key={row.name} className="grid grid-cols-[7.5rem_minmax(0,1fr)] items-center gap-3">
                      <dt className="text-sm text-slate-300">{row.name}</dt>
                      <dd className="flex items-center gap-3">
                        <span className="h-3 min-w-0 flex-1" aria-hidden="true">
                          <span
                            className={`block h-3 rounded-sm ${row.ours ? "bg-brand" : "bg-white/25"}`}
                            style={{ width: `${(row.value / result.max) * 100}%` }}
                          />
                        </span>
                        <span className="w-16 shrink-0 text-sm font-semibold tabular-nums text-white">{row.text}</span>
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            ))}
          </div>

          <h3 className="mt-12 text-sm font-semibold text-slate-300">개선 전후 재측정</h3>
          <p className="mt-2 text-sm text-slate-400">
            개선 후 같은 질문을 다시 넣어 보니, 답변당 근거 없는 주장이 2.56개에서 0.23개로 줄었어요.
          </p>

          <Link
            href="/dashboard"
            className="mt-10 inline-block rounded-control bg-white px-7 py-3 text-sm font-semibold text-slate-900 transition hover:bg-slate-100"
          >
            축구화 찾기 시작
          </Link>
        </div>
      </section>

      {/* ── Footer ── */}
      <footer className="border-t border-slate-200 bg-white py-8 dark:border-white/10 dark:bg-background">
        <div className="mx-auto max-w-7xl px-4 md:px-6 lg:px-8">
          <div className="flex flex-col items-center justify-between gap-4 sm:flex-row">
            <Link href="/" aria-label="BuyerAgent 홈" className="inline-flex items-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-transparent transition hover:opacity-80">
              <BrandLogo className="h-7 w-7" />
            </Link>
            <p className="text-xs text-slate-500">© 2026 BuyerAgent</p>
          </div>
        </div>
      </footer>
    </main>
  );
}
