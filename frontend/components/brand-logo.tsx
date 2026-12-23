import { useId, type ComponentProps } from "react";
import { cn } from "@/lib/utils";

type BrandLogoProps = Omit<ComponentProps<"svg">, "viewBox" | "children">;

// 축구화 캐릭터: 동그란 초록 몸통, 이마의 축구공 오각형, 스터드 발 2개. 이름은 감싼 링크의 aria-label이 맡는다.
export default function BrandLogo({ className, ...props }: BrandLogoProps) {
  const gradientId = `brand-logo-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  return (
    <svg
      viewBox="0 0 64 64"
      aria-hidden="true"
      focusable="false"
      className={cn("block h-9 w-9 shrink-0", className)}
      {...props}
    >
      <defs>
        <radialGradient id={gradientId} cx="35%" cy="28%" r="80%">
          <stop offset="0" stopColor="#4ade80" />
          <stop offset=".55" stopColor="#16a34a" />
          <stop offset="1" stopColor="#15803d" />
        </radialGradient>
      </defs>
      <g fill="#166534">
        <rect x="17" y="48" width="8" height="9" rx="4" />
        <rect x="39" y="48" width="8" height="9" rx="4" />
      </g>
      <circle cx="32" cy="30" r="22" fill={`url(#${gradientId})`} />
      <path d="M32 9.5l6.8 4.9-2.6 8h-8.4l-2.6-8z" fill="#dcfce7" />
      <ellipse cx="24" cy="31" rx="3.8" ry="4.6" fill="#0f172a" />
      <ellipse cx="40" cy="31" rx="3.8" ry="4.6" fill="#0f172a" />
      <circle cx="25.2" cy="29.3" r="1.4" fill="#fff" />
      <circle cx="41.2" cy="29.3" r="1.4" fill="#fff" />
      <ellipse cx="18" cy="37.5" rx="3" ry="1.8" fill="#fda4af" opacity=".6" />
      <ellipse cx="46" cy="37.5" rx="3" ry="1.8" fill="#fda4af" opacity=".6" />
      <path d="M28.5 39q3.5 2.8 7 0" stroke="#0f172a" strokeWidth="2.2" fill="none" strokeLinecap="round" />
    </svg>
  );
}
