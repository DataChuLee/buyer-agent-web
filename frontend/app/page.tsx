import Link from "next/link";
import Hero from "@/components/main/hero";
import ThemeToggle from "@/components/main/theme-toggle";
import BrandLogo from "@/components/brand-logo";
import { FileSearch, ListChecks, Store } from "lucide-react";

const features = [
  {
    icon: ListChecks,
    title: "빠진 조건은 먼저 물어봐요",
    description: "브랜드, 예산, 지면(FG·AG·TF) 중 빠진 게 있으면 추천 전에 확인해요.",
  },
  {
    icon: Store,
    title: "판매처 4곳 가격을 한 번에",
    description: "같은 모델을 판매처마다 찾아 가격과 구매 링크를 나란히 보여줘요.",
  },
  {
    icon: FileSearch,
    title: "왜 추천했는지 알려줘요",
    description: "판매처에서 모은 상품 정보로 비교하고, 대화에서 말한 취향은 다음 추천에도 반영해요.",
  },
];

const steps = [
  {
    number: "01",
    title: "찾는 축구화를 말하기",
    description: "예: \"나이키 10만원대 FG 추천하고 판매처별로 비교해줘\"",
  },
  {
    number: "02",
    title: "필요한 검색부터 진행",
    description: "추천, 판매처 검색, 비교 중 지금 필요한 것부터 해요.",
  },
  {
    number: "03",
    title: "카드에서 고르기",
    description: "판매처별 가격과 특징이 카드로 나와요.",
  },
];

const results = [
  { value: "3.38배", label: "더 빠른 답변", detail: "평균 201초 vs ChatGPT Agent 680초" },
  { value: "96.83%", label: "조건 정확도", detail: "ChatGPT Agent 88.89%" },
];

export default function Home() {
  return (
    <main className="bg-zinc-50 dark:bg-zinc-900">
      {/* ── Fixed Navbar ── */}
      <header className="fixed left-0 top-0 z-50 w-full border-b border-slate-200/60 bg-white/80 backdrop-blur-md dark:border-white/10 dark:bg-zinc-900/80">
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
        <div className="mx-auto flex w-full max-w-4xl flex-col items-center px-6 py-20 text-center">
          <h1 className="text-3xl font-bold leading-tight tracking-tight text-slate-900 sm:text-5xl md:text-6xl dark:text-white">
            나이키 10만원대 FG,
            <br />
            <span className="text-brand dark:text-brand-bright">어디가 제일 쌀까?</span>
          </h1>

          <p className="mt-6 max-w-2xl text-balance text-base leading-relaxed text-slate-600 sm:text-lg dark:text-slate-300">
            찾는 축구화를 말하면 판매처 4곳의 가격을 모아 비교해요.
          </p>

          <div className="mt-8 flex flex-col items-center gap-3 sm:flex-row">
            <Link
              href="/dashboard"
              className="rounded-control bg-brand px-7 py-3 text-sm font-semibold text-white transition hover:bg-brand-strong"
            >
              축구화 찾기 시작
            </Link>
            <a
              href="#how-it-works"
              className="rounded-control border border-slate-300 bg-white px-7 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-white/20 dark:bg-white/5 dark:text-white dark:hover:bg-white/10"
            >
              작동 방식 보기
            </a>
          </div>
        </div>
      </Hero>

      {/* ── Features ── */}
      <section id="features" className="mx-auto max-w-7xl px-4 py-24 md:px-6 lg:px-8">
        <div className="text-center">
          <h2 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl dark:text-white">
            하는 일
          </h2>
        </div>

        <div className="mt-14 grid gap-5 md:grid-cols-3">
          {features.map((feature) => (
            <div
              key={feature.title}
              className="rounded-card border border-slate-200 bg-white p-6 dark:border-white/10 dark:bg-zinc-800/50"
            >
              <feature.icon className="mb-4 size-6 text-brand dark:text-brand-bright" aria-hidden="true" />
              <h3 className="mb-2 text-base font-semibold text-slate-900 dark:text-white">{feature.title}</h3>
              <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-400">{feature.description}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ── How It Works ── */}
      <section id="how-it-works" className="bg-slate-50 py-24 dark:bg-zinc-800/30">
        <div className="mx-auto max-w-7xl px-4 md:px-6 lg:px-8">
          <div className="text-center">
            <h2 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl dark:text-white">
              사용 방법
            </h2>
          </div>

          <div className="mt-16 grid gap-10 md:grid-cols-3">
            {steps.map((step, i) => (
              <div key={step.number} className="relative text-center">
                {i < steps.length - 1 && (
                  <div className="absolute left-[calc(50%+2.5rem)] top-8 hidden h-px w-[calc(100%-5rem)] bg-slate-200 md:block dark:bg-white/10" />
                )}
                <div className="mx-auto mb-5 flex size-16 items-center justify-center rounded-full bg-slate-900 text-lg font-bold text-white dark:bg-white dark:text-slate-900">
                  {step.number}
                </div>
                <h3 className="mb-2 text-base font-semibold text-slate-900 dark:text-white">{step.title}</h3>
                <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-400">{step.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── Results ── */}
      <section id="results" className="bg-slate-900 py-24 dark:bg-zinc-800">
        <div className="mx-auto max-w-4xl px-4 text-center md:px-6">
          <h2 className="text-balance text-3xl font-bold tracking-tight text-white sm:text-4xl">
            ChatGPT Agent와 비교한 결과
          </h2>
          <p className="mt-4 text-slate-400">
            석사 논문 실험에서 같은 축구화 구매 질문을 Buyer{"\u00a0"}Agent와 ChatGPT{"\u00a0"}Agent에 줬어요.
          </p>

          <dl className="mx-auto mt-12 grid max-w-2xl gap-6 sm:grid-cols-2">
            {results.map((result) => (
              <div key={result.label} className="rounded-card border border-white/10 p-6">
                <dt className="text-sm text-slate-400">{result.label}</dt>
                <dd className="mt-2 text-4xl font-bold text-white">{result.value}</dd>
                <dd className="mt-1 text-xs text-slate-500">{result.detail}</dd>
              </div>
            ))}
          </dl>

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
      <footer className="border-t border-slate-200 bg-white py-8 dark:border-white/10 dark:bg-zinc-900">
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
