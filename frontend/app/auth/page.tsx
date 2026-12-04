import Hero from "@/components/main/hero";
import ThemeToggle from "@/components/main/theme-toggle";
import BackButton from "@/components/main/back-button";
import GoogleAuthActions from "@/components/auth/google-auth-actions";

export default function AuthPage() {
  return (
    <Hero fullHeight>
      <header className="absolute left-0 top-0 z-30 w-full">
        <div className="relative flex h-20 w-full items-center justify-between px-3 md:px-6 lg:px-8">
          <BackButton />
          <ThemeToggle />
        </div>
      </header>

      <section className="relative z-10 w-full px-6">
        <div className="mx-auto w-full max-w-md rounded-card border border-slate-200 bg-white p-8 text-center shadow-sm dark:border-white/10 dark:bg-zinc-800/60">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-500 dark:text-slate-300">
            Dashboard Access
          </p>
          <h1
            className="mt-4 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl dark:text-white"
          >
            Sign in to continue
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            Use Google once and move directly into your Buyer Agent dashboard.
          </p>

          <GoogleAuthActions />

          <p className="mt-5 text-xs text-slate-500 dark:text-slate-400">
            By continuing, you agree to our Terms and Privacy Policy.
          </p>
        </div>
      </section>
    </Hero>
  );
}
