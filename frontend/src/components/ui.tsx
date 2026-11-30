import type { ReactNode } from "react";
import type { Flag, RunStatus } from "../types";

const STATUS_STYLE: Record<RunStatus, string> = {
  queued: "bg-stone-100 text-stone-600",
  running: "bg-blue-50 text-blue-700",
  needs_input: "bg-amber-50 text-amber-800",
  awaiting_review: "bg-violet-50 text-violet-700",
  do_not_send: "bg-stone-200 text-stone-700",
  approved: "bg-emerald-50 text-emerald-700",
  rejected: "bg-rose-50 text-rose-700",
  failed: "bg-rose-100 text-rose-800",
};

const STATUS_LABEL: Record<RunStatus, string> = {
  queued: "Queued",
  running: "Running",
  needs_input: "Needs input",
  awaiting_review: "Ready for review",
  do_not_send: "Do not send",
  approved: "Approved",
  rejected: "Rejected",
  failed: "Failed",
};

export function StatusPill({ status }: { status: RunStatus }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLE[status]}`}>
      {status === "running" && <span className="h-1.5 w-1.5 rounded-full bg-blue-600 animate-pulse-dot" />}
      {STATUS_LABEL[status]}
    </span>
  );
}

const FLAG_STYLE = {
  info: "border-stone-200 bg-white text-stone-700",
  warn: "border-amber-200 bg-amber-50 text-amber-900",
  block: "border-rose-200 bg-rose-50 text-rose-900",
};

/** Plain-English names for flag codes: the dashboard is read by sales managers, not engineers. */
export const FLAG_LABEL: Record<string, string> = {
  EXCLUDED_ACCOUNT: "Excluded account",
  IDENTITY_AMBIGUOUS: "Who is this? Rep must confirm",
  IDENTITY_UNVERIFIED: "Identity not verified",
  ROLE_CHANGE_DETECTED: "Changed jobs — update CRM",
  NOT_A_BUYER: "No longer a buyer",
  UNGROUNDED_SIGNAL_DROPPED: "Unverifiable claim dropped",
  SENSITIVE_SIGNAL_SUPPRESSED: "Sensitive news held back",
  LOW_SIGNAL: "Little to personalise on",
  BAD_TIMING: "Bad timing — hold off",
  QA_FAILED: "Draft needs edits",
};
export const flagLabel = (code: string) => FLAG_LABEL[code] ?? code.replace(/_/g, " ").toLowerCase();

const CHIP_STYLE = { info: "bg-stone-100 text-stone-600", warn: "bg-amber-50 text-amber-800", block: "bg-rose-50 text-rose-700" };
const CODE_SEVERITY: Record<string, Flag["severity"]> = {
  EXCLUDED_ACCOUNT: "block",
  NOT_A_BUYER: "block",
  BAD_TIMING: "block",
  QA_FAILED: "block",
  UNGROUNDED_SIGNAL_DROPPED: "info",
};

/** Compact flag chips (dashboard): one per code, with a count when it repeats. */
export function FlagChips({ codes }: { codes: string[] }) {
  const counts = codes.reduce<Record<string, number>>((m, c) => ({ ...m, [c]: (m[c] ?? 0) + 1 }), {});
  return (
    <div className="flex flex-wrap gap-1">
      {Object.entries(counts).map(([code, n]) => (
        <span key={code} title={code} className={`whitespace-nowrap rounded px-1.5 py-0.5 text-[11px] ${CHIP_STYLE[CODE_SEVERITY[code] ?? "warn"]}`}>
          {flagLabel(code)}
          {n > 1 && <span className="ml-1 opacity-60">×{n}</span>}
        </span>
      ))}
    </div>
  );
}

export function FlagList({ flags }: { flags: Flag[] | undefined }) {
  if (!flags?.length) return null;
  const order = { block: 0, warn: 1, info: 2 };
  const sorted = [...flags].sort((a, b) => order[a.severity] - order[b.severity]);
  return (
    <div className="space-y-2">
      {sorted.map((f, i) => (
        <div key={i} className={`rounded-lg border px-3 py-2 text-sm ${FLAG_STYLE[f.severity]}`}>
          <div className="text-xs font-semibold" title={f.code}>
            {flagLabel(f.code)}
          </div>
          <div className="mt-0.5 leading-snug">{f.message}</div>
        </div>
      ))}
    </div>
  );
}

/** Plain-English names for QA checks. */
export const QA_LABEL: Record<string, string> = {
  length: "Short enough",
  no_placeholders: "No template placeholders",
  banned_phrases: "No clichés",
  claims_grounded: "Every claim has a source",
  sensitive_topics_avoided: "Avoids held-back news",
  formatting: "Readable formatting",
  subject_lines: "Subject lines",
  addressed_by_name: "Uses their name",
  judge_sensitive_mentions: "No hints at held-back news (AI review)",
  not_generic: "Not generic (AI review)",
  judge_unsupported_claims: "No unsupported claims (AI review)",
  tone: "Tone (AI review)",
};

export function Card({ title, right, children }: { title: string; right?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-stone-200 bg-white">
      <header className="flex items-center justify-between border-b border-stone-100 px-4 py-3">
        <h3 className="text-sm font-semibold text-stone-800">{title}</h3>
        {right}
      </header>
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Meter({ value }: { value: number }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-16 rounded-full bg-stone-100">
        <div className="h-1.5 rounded-full bg-stone-700" style={{ width: `${Math.round(value * 100)}%` }} />
      </div>
      <span className="tabular-nums text-xs text-stone-500">{value.toFixed(2)}</span>
    </div>
  );
}

export const fmtMs = (ms: number | null | undefined) =>
  ms == null ? "—" : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;

export const fmtCost = (usd: number | undefined) => (!usd ? "free" : `$${usd.toFixed(3)}`);

export const fmtWhen = (iso: string) => {
  const d = new Date(iso);
  const time = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === new Date().toDateString()) return time;
  return `${d.toLocaleDateString([], { day: "numeric", month: "short" })} ${time}`;
};
