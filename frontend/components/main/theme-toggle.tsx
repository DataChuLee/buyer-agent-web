"use client";

import { useSyncExternalStore } from "react";
import { Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";

interface ThemeToggleProps {
  className?: string;
}

const STORAGE_KEY = "theme-mode";

// html의 dark 클래스가 테마의 기준이다. 첫 값은 layout.tsx의 인라인 스크립트가 붙인다.
function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}

const getIsDark = () => document.documentElement.classList.contains("dark");
const getServerIsDark = () => true;

export default function ThemeToggle({ className }: ThemeToggleProps) {
  const isDark = useSyncExternalStore(subscribe, getIsDark, getServerIsDark);

  const toggle = () => {
    const next = !isDark;
    document.documentElement.classList.toggle("dark", next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next ? "dark" : "light");
    } catch {
      // 저장소를 못 쓰는 환경에서는 이번 방문에만 적용한다
    }
  };

  const Icon = isDark ? Sun : Moon;

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={isDark ? "라이트 모드로 전환" : "다크 모드로 전환"}
      className={cn(
        "inline-flex size-9 shrink-0 items-center justify-center rounded-full border transition",
        "border-slate-300 text-slate-600 hover:bg-slate-100 hover:text-slate-900",
        "dark:border-white/15 dark:text-slate-300 dark:hover:bg-white/10 dark:hover:text-white",
        className
      )}
    >
      <Icon className="size-4" aria-hidden="true" />
    </button>
  );
}
