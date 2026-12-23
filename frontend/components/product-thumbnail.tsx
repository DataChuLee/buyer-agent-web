"use client";

import Image from "next/image";
import { useState } from "react";

// 비교표 상품 썸네일. 이미지가 없거나 불러오지 못하면 같은 크기의 "이미지 없음" 상자 (docs/specs/comparison-thumbnail.md)
// 비교표는 줄마다 wide·narrow 두 개를 렌더링하고 CSS(컨테이너 쿼리)로 하나만 보인다.
// wide: 넓은 표에서만 보임(상품명 왼쪽 64px, 숨김도 여기서 정함). narrow: 48px, 좁은 표의 둘째 줄에 있어 부모 줄이 넓은 표에서 숨겨진다
// 실패 상태는 주소별로 기억해, 같은 줄에 다른 주소가 들어오면 다시 불러온다
export default function ProductThumbnail({ src, variant }: { src?: string | null; variant: "wide" | "narrow" }) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const px = variant === "wide" ? 64 : 48;
  const box = variant === "wide" ? "size-16 hidden @2xl:flex" : "size-12 flex";

  if (src && failedSrc !== src) {
    return (
      <Image
        src={src}
        alt=""
        width={px}
        height={px}
        unoptimized
        data-thumb="image"
        onError={() => setFailedSrc(src)}
        className={`${box} shrink-0 rounded-control bg-white object-contain p-1`}
      />
    );
  }

  return (
    <div
      data-thumb="empty"
      className={`${box} shrink-0 items-center justify-center rounded-control bg-ink/[0.05] text-center text-[10px] leading-tight text-slate-600 dark:text-slate-400`}
    >
      <span aria-hidden="true">이미지 없음</span>
    </div>
  );
}
