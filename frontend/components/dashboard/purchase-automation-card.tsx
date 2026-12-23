"use client";

import {
  canStartAutomation,
  getRunStatusLabel,
  type CheckoutSession,
  type LocalAutomationRun,
  type PurchaseStatus,
} from "@/lib/purchase-automation";

type PurchaseAutomationCardProps = {
  purchaseStatus?: PurchaseStatus;
  checkoutSession?: CheckoutSession | null;
  run?: LocalAutomationRun | null;
  pending?: boolean;
  errorMessage?: string | null;
  onStart: () => void;
  onOpenApproval: () => void;
  onCancel: () => void;
};

export default function PurchaseAutomationCard({
  purchaseStatus,
  checkoutSession,
  run,
  pending = false,
  errorMessage,
  onStart,
  onOpenApproval,
  onCancel,
}: PurchaseAutomationCardProps) {
  if (!checkoutSession) {
    return null;
  }

  const ready = canStartAutomation(purchaseStatus, checkoutSession);
  const statusText = run ? getRunStatusLabel(run.status) : ready ? "결제 전 자동 주문 준비 가능" : "구매 정보 확인 필요";
  const totalText = run?.detected_total ?? checkoutSession.product.price ?? "확인 중";

  return (
    <section className="rounded-card border border-brand-bright/20 bg-brand/[0.06] p-5 text-ink">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <p className="text-xs font-semibold text-brand dark:text-brand-bright">
            자동 주문
          </p>
          <h3 className="text-lg font-semibold text-ink">{checkoutSession.product.name}</h3>
          <p className="text-sm text-slate-700 dark:text-slate-300">{statusText}</p>
        </div>
        <div className="rounded-full border border-ink/10 bg-ink/5 px-3 py-1 text-xs text-slate-800 dark:text-slate-200">
          예상 결제금액 {totalText}
        </div>
      </div>

      <dl className="mt-4 grid gap-3 text-sm text-slate-700 dark:text-slate-300 md:grid-cols-2">
        <div className="rounded-card border border-ink/8 bg-surface-0/60 dark:bg-black/15 p-3">
          <dt className="text-xs font-medium text-slate-600 dark:text-slate-400">옵션</dt>
          <dd className="mt-2 text-ink">
            사이즈 {checkoutSession.product.size ?? "-"} / 수량 {checkoutSession.product.quantity ?? 1}
          </dd>
        </div>
        <div className="rounded-card border border-ink/8 bg-surface-0/60 dark:bg-black/15 p-3">
          <dt className="text-xs font-medium text-slate-600 dark:text-slate-400">배송지</dt>
          <dd className="mt-2 text-ink">{checkoutSession.shipping_info.recipient_name ?? "-"}</dd>
          <dd className="mt-1 text-slate-700 dark:text-slate-300">
            {checkoutSession.shipping_info.address ?? ""} {checkoutSession.shipping_info.detail_address ?? ""}
          </dd>
        </div>
      </dl>

      {run?.error_message || errorMessage ? (
        <p className="mt-4 rounded-card border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-sm text-rose-700 dark:text-rose-200">
          {run?.error_message ?? errorMessage}
        </p>
      ) : null}

      <div className="mt-4 flex flex-wrap gap-3">
        {!run && ready ? (
          <button
            type="button"
            onClick={onStart}
            disabled={pending}
            className="rounded-control bg-brand-bright px-4 py-2 text-sm font-medium text-slate-950 transition hover:bg-brand-soft disabled:cursor-not-allowed disabled:bg-brand-bright/40"
          >
            {pending ? "자동 주문 준비 중..." : "자동 주문 준비 시작"}
          </button>
        ) : null}

        {run?.status === "running" ? (
          <button
            type="button"
            disabled
            className="rounded-control border border-ink/10 bg-ink/5 px-4 py-2 text-sm text-slate-700 dark:text-slate-300"
          >
            자동 주문 준비 중...
          </button>
        ) : null}

        {run?.status === "awaiting_final_approval" ? (
          <>
            <button
              type="button"
              onClick={onOpenApproval}
              className="rounded-control bg-brand-bright px-4 py-2 text-sm font-medium text-slate-950 transition hover:bg-brand-soft"
            >
              최종 승인 열기
            </button>
            <button
              type="button"
              onClick={onCancel}
              className="rounded-control border border-ink/10 bg-ink/5 px-4 py-2 text-sm text-slate-800 dark:text-slate-200 transition hover:bg-ink/10"
            >
              자동 주문 취소
            </button>
          </>
        ) : null}

        {run && run.status !== "running" && run.status !== "awaiting_final_approval" && ready ? (
          <button
            type="button"
            onClick={onStart}
            disabled={pending}
            className="rounded-control border border-ink/10 bg-ink/5 px-4 py-2 text-sm text-slate-800 dark:text-slate-200 transition hover:bg-ink/10 disabled:cursor-not-allowed"
          >
            다시 시도
          </button>
        ) : null}
      </div>
    </section>
  );
}
