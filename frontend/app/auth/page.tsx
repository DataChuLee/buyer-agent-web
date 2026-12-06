import Hero from "@/components/main/hero";
import ThemeToggle from "@/components/main/theme-toggle";
import Link from "next/link";
import BrandLogo from "@/components/brand-logo";
import GoogleAuthActions from "@/components/auth/google-auth-actions";

export default function AuthPage() {
  return (
    <Hero fullHeight>
      <header className="absolute left-0 top-0 z-30 w-full">
        <div className="relative flex h-20 w-full items-center justify-between px-3 md:px-6 lg:px-8">
          <Link href="/" aria-label="BuyerAgent 홈" className="inline-flex items-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-transparent transition hover:opacity-80">
            <BrandLogo className="h-9 w-9" />
          </Link>
          <ThemeToggle />
        </div>
      </header>

      <section className="relative z-10 w-full px-6">
        <div className="mx-auto w-full max-w-md rounded-card border border-slate-200 bg-white p-8 text-center shadow-sm dark:border-white/10 dark:bg-zinc-800/60">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl dark:text-white">
            로그인하고 시작하기
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            Google 계정으로 로그인하면 바로 축구화 찾기 화면으로 이동해요.
          </p>

          <GoogleAuthActions />
        </div>
      </section>
    </Hero>
  );
}
