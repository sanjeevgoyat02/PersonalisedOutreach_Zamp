import { useEffect, useRef } from "react";
import type { RunEvent, StageMeta, StageRecord } from "../types";
import { fmtMs } from "./ui";

const ICON: Record<string, { glyph: string; cls: string }> = {
  pending: { glyph: "○", cls: "text-stone-300" },
  running: { glyph: "●", cls: "text-blue-600 animate-pulse-dot border-blue-200" },
  ok: { glyph: "✓", cls: "text-emerald-600" },
  warn: { glyph: "!", cls: "text-amber-600" },
  needs_input: { glyph: "?", cls: "text-amber-600 border-amber-300" },
  stop: { glyph: "■", cls: "text-stone-600" },
  failed: { glyph: "✕", cls: "text-rose-600" },
};

type Line = { kind: "search"; query: string; results?: string } | { kind: "text"; text: string; tone: string };

/** Turn the raw log into something readable: each search becomes one chip with its result count. */
function toLines(logs: RunEvent[]): Line[] {
  const out: Line[] = [];
  for (const l of logs) {
    const msg = l.message ?? "";
    const last = out[out.length - 1];
    if (msg.startsWith("Searching: ")) {
      out.push({ kind: "search", query: msg.slice("Searching: ".length) });
    } else if (last?.kind === "search" && !last.results && /^\d+ (new )?results$/.test(msg)) {
      last.results = msg.replace(" new", "");
    } else {
      const tone = /retrying|timed out|busy|rate-limited/i.test(msg)
        ? "text-amber-700"
        : /safety net|held back|dropped|✗/i.test(msg)
          ? "text-rose-700"
          : "text-stone-600";
      out.push({ kind: "text", text: msg, tone });
    }
  }
  return out;
}

function StageLog({ logs, follow }: { logs: RunEvent[]; follow: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (follow && ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [logs.length, follow]);
  const lines = toLines(logs);
  const searches = lines.filter((l) => l.kind === "search");
  const texts = lines.filter((l) => l.kind === "text");
  return (
    <div ref={ref} className="mt-2 max-h-72 space-y-1.5 overflow-y-auto border-l-2 border-stone-100 pl-3">
      {searches.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {searches.map((s, i) => (
            <span key={i} className="max-w-full rounded-lg bg-blue-50 px-2 py-0.5 text-[11px] leading-4 text-blue-800">
              <span aria-hidden>⌕ </span>
              {s.query}
              <span className="whitespace-nowrap text-blue-500">{s.results ? ` · ${s.results}` : " · …"}</span>
            </span>
          ))}
        </div>
      )}
      <ul className="space-y-0.5 font-mono text-[11px] leading-5">
        {texts.map((l, i) => (
          <li key={i} className={l.tone}>
            {l.text}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Live run view: one row per stage with status, summary, duration and its streamed log. */
export function StageTimeline({
  stages,
  records,
  events,
}: {
  stages: StageMeta[];
  records: Record<string, StageRecord>;
  events: RunEvent[];
}) {
  return (
    <ol className="space-y-1">
      {stages.map((s, i) => {
        const rec = records?.[s.name];
        const status: string = rec?.status ?? "pending";
        const icon = ICON[status] ?? ICON.pending;
        const logs = events.filter((e) => e.stage === s.name && e.type === "stage_log");
        const live = status === "running";
        const open = live || status === "needs_input" || status === "failed" || status === "stop";
        return (
          <li key={s.name} className="relative pl-8">
            {i < stages.length - 1 && <span className="absolute left-[11px] top-7 h-[calc(100%-12px)] w-px bg-stone-200" />}
            <span
              className={`absolute left-0 top-1.5 flex h-6 w-6 items-center justify-center rounded-full border border-stone-200 bg-white text-xs font-bold ${icon.cls}`}
            >
              {icon.glyph}
            </span>
            <details open={open} className={`group rounded-lg px-2 py-1.5 ${live ? "bg-blue-50/40" : "hover:bg-stone-50"}`}>
              <summary className="flex cursor-pointer list-none items-baseline justify-between gap-3">
                <div>
                  <div className={`text-sm font-medium ${status === "pending" ? "text-stone-400" : "text-stone-800"}`}>
                    {s.label}
                    {logs.length > 0 && !open && <span className="ml-1.5 text-[10px] font-normal text-stone-400 group-open:hidden">▸ details</span>}
                  </div>
                  <div className="text-xs text-stone-500">{rec?.summary ?? (live ? "Working…" : s.description)}</div>
                </div>
                <span className="shrink-0 tabular-nums text-xs text-stone-400">{live ? "…" : fmtMs(rec?.duration_ms)}</span>
              </summary>
              {logs.length > 0 && <StageLog logs={logs} follow={live} />}
            </details>
          </li>
        );
      })}
    </ol>
  );
}
