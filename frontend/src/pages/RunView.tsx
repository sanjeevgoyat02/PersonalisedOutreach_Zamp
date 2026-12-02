import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import { CandidatePicker } from "../components/CandidatePicker";
import { DraftReview } from "../components/DraftReview";
import { SignalsTable } from "../components/SignalsTable";
import { StageTimeline } from "../components/StageTimeline";
import { Card, FlagList, QA_LABEL, StatusPill, fmtCost, fmtMs, flagLabel } from "../components/ui";
import type { Run, StageMeta } from "../types";
import { useRunStream } from "../useRunStream";

/** Ticks once a second while the run is in flight, so the header shows real elapsed time. */
function useElapsed(run: Run | null) {
  const [now, setNow] = useState(Date.now());
  const active = run?.status === "running" || run?.status === "queued";
  useEffect(() => {
    if (!active) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [active]);
  if (!run) return null;
  if (!active) return fmtMs(run.duration_ms);
  return `${Math.max(0, Math.round((now - new Date(run.created_at).getTime()) / 1000))} s…`;
}

/** What happened, in one sentence, for runs that didn't end with a draft to review. */
function Outcome({ run }: { run: Run }) {
  const st = run.state;
  const blocking = (st.flags ?? []).filter((f) => f.severity === "block");
  if (run.status === "do_not_send") {
    const why = blocking[0];
    return (
      <div className="rounded-xl border-2 border-stone-300 bg-white p-5">
        <div className="text-xs font-semibold uppercase tracking-wide text-stone-500">Recommendation</div>
        <h2 className="mt-1 text-lg font-semibold text-stone-900">Don't contact this prospect</h2>
        {why && (
          <p className="mt-1 text-sm text-stone-700">
            <span className="font-medium">{flagLabel(why.code)}:</span> {why.message}
          </p>
        )}
        <p className="mt-3 text-xs text-stone-500">
          The process stopped at <span className="font-medium">{Object.keys(st.stages ?? {}).pop()}</span> before writing anything, so no
          research or drafting was wasted on a message that shouldn't go out.
        </p>
      </div>
    );
  }
  if (run.status === "failed") {
    return (
      <div className="rounded-xl border-2 border-rose-200 bg-rose-50 p-5">
        <h2 className="text-lg font-semibold text-rose-900">The run failed</h2>
        <p className="mt-1 font-mono text-xs text-rose-800">{run.error}</p>
        <p className="mt-2 text-sm text-rose-900">
          {/location is not supported/i.test(run.error ?? "")
            ? "Nothing was drafted. The AI provider refused requests from the server's region, so a retry won't help: the server must run from a supported region (or replay recorded runs)."
            : "Nothing was drafted. Try again; if the AI service was busy, a retry usually works."}
        </p>
      </div>
    );
  }
  return null;
}

export function RunView() {
  const { id = "" } = useParams();
  const { run, events, connected, refetch } = useRunStream(id);
  const [stages, setStages] = useState<StageMeta[]>([]);
  const elapsed = useElapsed(run);
  useEffect(() => {
    api.stages().then(setStages);
  }, []);

  if (!run) return <div className="mx-auto max-w-7xl px-6 py-8 text-stone-500">Loading run…</div>;
  // A just-created or queued run may not have every field yet; render it rather than crash.
  const st = { ...run.state, stages: run.state?.stages ?? {}, flags: run.state?.flags ?? [] };
  const hook = st.hook_choice?.primary;
  const t = st.target ?? {};
  const inFlight = run.status === "running" || run.status === "queued";
  const usedUrls = new Set((st.scored_signals ?? []).filter((s) => hook?.signal_ids.includes(s.id)).map((s) => s.source_url));

  return (
    <div className="mx-auto max-w-7xl px-6 py-6">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/" className="text-xs text-stone-400 hover:text-stone-700">← All runs</Link>
          <h1 className="text-xl font-semibold">
            {(t.full_name as string) ?? run.prospect.full_name}
            <span className="font-normal text-stone-500">
              {" "}· {(t.title as string) ?? run.prospect.title} · {(t.company as string) ?? run.prospect.company}
            </span>
          </h1>
          {t.company && t.company !== run.prospect.company && (
            <div className="text-xs text-amber-700">Your list said: {run.prospect.title} · {run.prospect.company}</div>
          )}
        </div>
        <div className="flex items-center gap-3 text-xs text-stone-500">
          <span className="tabular-nums">{elapsed}</span>
          {st.usage && (
            <span>
              {st.usage.web_searches} searches · {fmtCost(st.usage.cost_usd)}
            </span>
          )}
          <span className="flex items-center gap-1.5" title={connected ? "Live updates connected" : "Reconnecting…"}>
            <span className={`h-2 w-2 rounded-full ${connected ? "bg-emerald-500" : "bg-stone-300"}`} />
            {inFlight && (connected ? "live" : "reconnecting")}
          </span>
          <StatusPill status={run.status} />
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        {/* Left: live stage timeline + flags */}
        <aside className="min-w-0 space-y-4">
          <Card title="Pipeline">
            <StageTimeline stages={stages} records={st.stages} events={events} />
          </Card>
          <FlagList flags={st.flags} />
        </aside>

        {/* Right: outputs, filling in as stages complete */}
        <main className="min-w-0 space-y-6">
          <Outcome run={run} />

          {run.status === "needs_input" && st.resolution && (
            <CandidatePicker runId={run.id} candidates={st.resolution.candidates} onDone={refetch} />
          )}

          {hook && (
            <Card
              title="Chosen hook"
              right={
                <span className="text-xs text-stone-500">
                  {hook.personalisation_level}-level · confidence {hook.confidence.toFixed(2)}
                </span>
              }
            >
              <p className="text-base font-medium text-stone-900">{hook.angle}</p>
              <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-stone-400">Why it matters to them</dt>
                  <dd className="text-stone-700">{hook.why_it_matters}</dd>
                </div>
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-stone-400">Bridge to our offer</dt>
                  <dd className="text-stone-700">{hook.bridge_to_offer}</dd>
                </div>
              </dl>
            </Card>
          )}

          {st.draft && <DraftReview run={run} onChange={refetch} />}

          {st.qa && (
            <Card
              title="Quality gate"
              right={
                <span className={`text-xs font-medium ${st.qa.passed ? "text-emerald-700" : "text-rose-700"}`}>
                  {st.qa.passed ? "passed" : "issues remain — edit before sending"}
                  {st.qa.revisions ? ` · ${st.qa.revisions} automatic rewrite` : ""}
                </span>
              }
            >
              <ul className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
                {st.qa.checks.map((c) => (
                  <li key={c.name} className="flex gap-2" title={c.name}>
                    <span className={c.passed ? "text-emerald-600" : c.severity === "block" ? "text-rose-600" : "text-amber-600"}>
                      {c.passed ? "✓" : c.severity === "block" ? "✕" : "!"}
                    </span>
                    <span>
                      <span className="font-medium text-stone-800">{QA_LABEL[c.name] ?? c.name}</span>{" "}
                      <span className="text-stone-500">{c.detail}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          )}

          {st.scored_signals && (
            <Card title={`Signals (${st.scored_signals.filter((s) => s.eligible).length} of ${st.scored_signals.length} usable)`}>
              <SignalsTable signals={st.scored_signals} hookIds={hook?.signal_ids ?? []} />
            </Card>
          )}

          {st.sources && st.sources.length > 0 && (
            <details className="rounded-xl border border-stone-200 bg-white">
              <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-stone-800">
                Sources searched ({st.sources.length}){" "}
                <span className="font-normal text-stone-500">— the only links the AI was allowed to cite</span>
              </summary>
              <ul className="max-h-80 space-y-1 overflow-y-auto border-t border-stone-100 px-4 py-3 text-xs">
                {st.sources.map((s) => (
                  <li key={s.url} className="flex gap-2">
                    <span className={`w-12 shrink-0 ${usedUrls.has(s.url) ? "font-semibold text-violet-700" : "text-stone-400"}`}>
                      {usedUrls.has(s.url) ? "in draft" : s.page_age ?? ""}
                    </span>
                    <a href={s.url} target="_blank" rel="noreferrer" className="truncate text-stone-600 hover:text-stone-900 hover:underline">
                      {s.title || s.url}
                    </a>
                  </li>
                ))}
              </ul>
            </details>
          )}

          {!hook && !st.draft && inFlight && (
            <div className="rounded-xl border border-dashed border-stone-300 p-10 text-center text-sm text-stone-500">
              {run.status === "queued"
                ? "Waiting for a free slot behind other runs — it starts automatically, no need to refresh."
                : "Researching… results appear here as each stage completes. Follow along in the pipeline on the left."}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
