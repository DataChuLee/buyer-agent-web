"use client";

import { useState } from "react";
import { buildConditionPrompt, type QuickConditions as Selection } from "@/lib/price-comparison";

// backend/Agent/LangGraph_buyeragent_with_personalization.py의 _CONDITION_QUESTIONS와 같은 값.
// "상관없음"·"가격 무관"·"잘 모르겠어요"는 고르지 않은 것과 같아 넣지 않는다.
const GROUPS: { key: keyof Selection; label: string; options: string[] }[] = [
  { key: "brand", label: "브랜드", options: ["나이키", "아디다스", "푸마", "미즈노"] },
  { key: "surface", label: "지면", options: ["FG", "AG", "TF", "IC"] },
  { key: "budget", label: "예산", options: ["10만원대", "20만원 이하", "30만원 이하"] },
];

export default function QuickConditions({ onSubmit }: { onSubmit: (prompt: string) => void }) {
  const [selection, setSelection] = useState<Selection>({});
  const prompt = buildConditionPrompt(selection);

  const toggle = (key: keyof Selection, value: string) =>
    setSelection((prev) => ({ ...prev, [key]: prev[key] === value ? null : value }));

  return (
    <div className="space-y-3">
      {GROUPS.map((group) => (
        <div key={group.key} role="group" aria-label={group.label} className="flex items-start gap-3">
          <span className="w-12 shrink-0 pt-1.5 text-sm text-slate-600 dark:text-slate-400">{group.label}</span>
          <div className="flex flex-wrap gap-2">
            {group.options.map((option) => {
              const selected = selection[group.key] === option;
              return (
                <button
                  key={option}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => toggle(group.key, option)}
                  className={`rounded-control border px-3 py-1.5 text-sm transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand ${
                    selected
                      ? "border-brand bg-brand text-white"
                      : "border-ink/[0.12] text-slate-700 hover:border-ink/25 hover:text-ink dark:text-slate-300"
                  }`}
                >
                  {option}
                </button>
              );
            })}
          </div>
        </div>
      ))}

      <div className="pl-15">
        <button
          type="button"
          disabled={!prompt}
          onClick={() => {
            if (!prompt) return;
            onSubmit(prompt);
            setSelection({});
          }}
          className="rounded-control bg-brand px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:cursor-not-allowed disabled:bg-ink/10 disabled:text-slate-500"
        >
          이 조건으로 찾기
        </button>
      </div>
    </div>
  );
}
