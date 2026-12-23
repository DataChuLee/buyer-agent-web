import { type ReactNode } from "react";
import { cn } from "@/lib/utils";

interface HeroProps {
  children: ReactNode;
  className?: string;
  /** true면 화면 전체 높이(로그인 화면), 아니면 화면 높이의 70%(랜딩) */
  fullHeight?: boolean;
}

export default function Hero({ className, children, fullHeight = false }: HeroProps) {
  return (
    <section
      className={cn(
        "relative flex flex-col items-center justify-center bg-neutral-50 text-slate-950 dark:bg-background",
        fullHeight ? "min-h-screen" : "min-h-[70vh]",
        className
      )}
    >
      {children}
    </section>
  );
}
