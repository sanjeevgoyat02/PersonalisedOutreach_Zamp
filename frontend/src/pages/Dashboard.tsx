import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { FlagChips, StatusPill, flagLabel, fmtMs, fmtWhen } from "../components/ui";
import type { Batch, RunStatus, RunSummary } from "../types";

const FILTERS: (RunStatus | "")[] = ["", "running", "needs_input", "awaiting_review", "approved", "rejected", "do_not_send", "failed"];
const FILTER_LABEL: Record<string, string> = {
  "": "All",
  running: "Running",
  needs_input: "Needs input",
  awaiting_review: "Ready for review",
  approved: "Approved",
  rejected: "Rejected",
  do_not_send: "Do not send",
  failed: "Failed",
};
const LEVEL_STYLE: Record<string, string> = { person: "bg-violet-600", company: "bg-violet-400", role: "bg-stone-400" };
const LEVEL_HELP: Record<string, string> = {
  person: "about them personally",
  company: "about their company",
  role: "about their role only",
};

/** One horizontal bar per item; plain divs, no chart library. */
function Bars({ items, colour }: { items: { label: string; value: number; cls?: string; hint?: string }[]; colour: string }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  if (!items.length) return <p className="text-xs text-stone-400">No data yet.</p>;
  return (
    <ul className="space-y-1.5">
      {items.map((i) => (
        <li key={i.label} className="grid grid-cols-[200px_1fr_24px] items-center gap-2 text-xs" title={i.hint}>
          <span className="truncate text-stone-600">{i.label}</span>
          <span className="h-2 rounded-full bg-stone-100">
            <span className={`block h-2 rounded-full ${i.cls ?? colour}`} style={{ width: `${(i.value / max) * 100}%` }} />
          </span>
          <span className="text-right tabular-nums text-stone-500">{i.value}</span>
        </li>
      ))}
    </ul>
  );
}

export function Dashboard() {
  const nav = useNavigate();
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [stats, setStats] = useState<Record<string, any> | null>(null);
  const [status, setStatus] = useState<string>("");
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [params, setParams] = useSearchParams();
  const batch = params.get("batch") ?? "";
  const current = batches.find((b) => b.id === batch);
  const setBatch = (id: string) => setParams(id ? { batch: id } : {});

  useEffect(() => {
    const load = () => {
      Promise.all([api.listRuns({ status, q, batch }), api.stats(), api.listBatches()])
        .then(([r, s, b]) => {
          setRuns(r);
          setStats(s);
          setBatches(b);
          setError(null);
        })
        .catch((e) => setError((e as Error).message));
    };
    load();
    const t = window.setInterval(load, 3000); // cheap polling keeps the table live
    return () => window.clearInterval(t);
  }, [status, q, batch]);

  const tiles = stats && [
    { label: "Prospects researched", value: stats.total },
    { label: "Ready for review", value: stats.by_status.awaiting_review ?? 0 },
    { label: "Need your input", value: stats.by_status.needs_input ?? 0 },
    { label: "Stopped (do not send)", value: stats.by_status.do_not_send ?? 0 },
    { label: "Approval rate", value: stats.approval_rate == null ? "—" : `${Math.round(stats.approval_rate * 100)}%` },
    { label: "Avg research time", value: fmtMs(stats.avg_duration_ms) },
  ];
  const mix = stats
    ? (["person", "company", "role"] as const)
        .filter((k) => stats.personalisation_mix[k])
        .map((k) => ({ label: `${k}-level`, value: stats.personalisation_mix[k], cls: LEVEL_STYLE[k], hint: LEVEL_HELP[k] }))
    : [];
  const topFlags = stats ? Object.entries(stats.top_flags as Record<string, number>).map(([k, v]) => ({ label: flagLabel(k), value: v })) : [];

  return (
    <div className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Runs</h1>
          <p className="text-sm text-stone-500">Every prospect researched, what was found, and what happened to the draft.</p>
        </div>
        <Link to="/new" className="rounded-lg bg-stone-900 px-4 py-2 text-sm font-medium text-white hover:bg-stone-700">
          New prospect
        </Link>
      </div>

      {error && <div className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">Can't reach the server: {error}</div>}

      {tiles ? (
        <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {tiles.map((t) => (
            <div key={t.label} className="rounded-xl border border-stone-200 bg-white px-4 py-3">
              <div className="text-xs text-stone-500">{t.label}</div>
              <div className="mt-1 text-2xl font-semibold tabular-nums">{t.value}</div>
            </div>
          ))}
        </div>
      ) : (
        <div className="mb-4 h-[74px] animate-pulse rounded-xl bg-stone-100" />
      )}

      {stats && stats.total > 0 && (
        <div className="mb-6 grid gap-3 md:grid-cols-2">
          <div className="rounded-xl border border-stone-200 bg-white px-4 py-3">
            <div className="mb-2 text-xs font-medium text-stone-500">How personal were the drafts?</div>
            <Bars items={mix} colour="bg-violet-500" />
          </div>
          <div className="rounded-xl border border-stone-200 bg-white px-4 py-3">
            <div className="mb-2 text-xs font-medium text-stone-500">What the process caught</div>
            <Bars items={topFlags} colour="bg-amber-400" />
          </div>
        </div>
      )}

      {batches.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
          <span className="text-stone-500">Uploaded lists:</span>
          {batches.slice(0, 6).map((b) => (
            <button
              key={b.id}
              onClick={() => setBatch(batch === b.id ? "" : b.id)}
              className={`rounded-full px-3 py-1 ${batch === b.id ? "bg-violet-600 text-white" : "bg-white text-stone-600 ring-1 ring-stone-200 hover:ring-stone-400"}`}
            >
              {b.source.toUpperCase()} · {b.label} ({b.total})
            </button>
          ))}
        </div>
      )}

      {current && (
        <div className="mb-4 rounded-xl border border-violet-200 bg-violet-50 px-4 py-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="font-semibold text-violet-900">{current.label}</span>
              <span className="text-violet-800">
                {" "}· {current.source.toUpperCase()} upload · {current.total} prospects ·{" "}
                {(current.by_status.queued ?? 0) + (current.by_status.running ?? 0) > 0
                  ? `${(current.by_status.queued ?? 0) + (current.by_status.running ?? 0)} still researching`
                  : "all done"}
              </span>
            </div>
            <button onClick={() => setBatch("")} className="text-xs text-violet-800 underline">Show all runs</button>
          </div>
          <div className="mt-2 flex flex-wrap gap-3 text-xs text-violet-900">
            {Object.entries(current.by_status).map(([k, v]) => (
              <span key={k}>
                {FILTER_LABEL[k] ?? k}: <span className="font-semibold">{v}</span>
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        {FILTERS.map((f) => (
          <button
            key={f || "all"}
            onClick={() => setStatus(f)}
            className={`rounded-full px-3 py-1 text-xs ${status === f ? "bg-stone-900 text-white" : "bg-white text-stone-600 ring-1 ring-stone-200 hover:ring-stone-400"}`}
          >
            {FILTER_LABEL[f]}
          </button>
        ))}
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search name or company"
          className="ml-auto w-64 rounded-lg border border-stone-200 bg-white px-3 py-1.5 text-sm"
        />
      </div>

      <div className="overflow-x-auto rounded-xl border border-stone-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="bg-stone-50 text-xs uppercase tracking-wide text-stone-400">
            <tr>
              <th className="px-4 py-2.5 font-medium">Prospect</th>
              <th className="px-4 py-2.5 font-medium">Status</th>
              <th className="px-4 py-2.5 font-medium">Hook</th>
              <th className="px-4 py-2.5 font-medium">Flags</th>
              <th className="px-4 py-2.5 text-right font-medium">Time</th>
              <th className="px-4 py-2.5 text-right font-medium">When</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-stone-100">
            {runs?.map((r) => (
              <tr key={r.id} onClick={() => nav(`/runs/${r.id}`)} className="cursor-pointer align-top hover:bg-stone-50">
                <td className="px-4 py-3">
                  <div className="font-medium">{r.prospect.full_name}</div>
                  <div className="text-xs text-stone-500">
                    {r.resolved_title ?? r.prospect.title} · {r.resolved_company ?? r.prospect.company}
                  </div>
                  {r.resolved_company && r.resolved_company !== r.prospect.company && (
                    <div className="text-xs text-amber-700">list said: {r.prospect.company}</div>
                  )}
                  {r.batch_id && !batch && (
                    <div className="mt-0.5 text-[11px] text-violet-700">
                      from {batches.find((b) => b.id === r.batch_id)?.label ?? "an upload"}
                    </div>
                  )}
                </td>
                <td className="px-4 py-3"><StatusPill status={r.status} /></td>
                <td className="max-w-md px-4 py-3">
                  {r.hook ? (
                    <>
                      <span className="mr-1.5 rounded bg-stone-100 px-1.5 text-[10px] uppercase text-stone-500">{r.personalisation_level}</span>
                      <span className="line-clamp-2 inline text-stone-700">{r.hook}</span>
                    </>
                  ) : (
                    <span className="text-stone-400">—</span>
                  )}
                </td>
                <td className="max-w-[260px] px-4 py-3">
                  <FlagChips codes={r.flags} />
                </td>
                <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums text-xs text-stone-500">{fmtMs(r.duration_ms)}</td>
                <td className="whitespace-nowrap px-4 py-3 text-right text-xs text-stone-500">{fmtWhen(r.created_at)}</td>
              </tr>
            ))}
            {runs && !runs.length && (
              <tr>
                <td colSpan={6} className="px-4 py-12 text-center text-stone-500">
                  {status || q || batch ? "No runs match this filter." : <>No runs yet. <Link to="/new" className="underline">Research your first prospect</Link>.</>}
                </td>
              </tr>
            )}
            {!runs && (
              <tr>
                <td colSpan={6} className="px-4 py-12 text-center text-stone-400">Loading…</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
