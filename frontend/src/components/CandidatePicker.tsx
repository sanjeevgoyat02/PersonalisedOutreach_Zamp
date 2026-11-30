import { useState } from "react";
import { api } from "../api";
import type { Candidate } from "../types";

/** Shown when the pipeline pauses on an ambiguous identity. The rep decides, not the model. */
export function CandidatePicker({ runId, candidates, onDone }: { runId: string; candidates: Candidate[]; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const pick = async (body: { candidate_id?: string; use_input?: boolean }) => {
    setBusy(true);
    try {
      await api.resolve(runId, body);
      onDone();
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="rounded-xl border-2 border-amber-300 bg-amber-50 p-4">
      <h3 className="font-semibold text-amber-900">
        {candidates.length ? "Which person did you mean?" : "We couldn't confirm who this is"}
      </h3>
      <p className="mt-1 text-sm text-amber-900/80">
        {candidates.length
          ? candidates.length === 1
            ? "Found one public match, but it doesn't clearly fit what you entered (see the flag on the left). Researching the wrong person is worse than asking, so the run is paused until you confirm."
            : `Found ${candidates.length} plausible matches. Researching the wrong person is worse than asking, so the run is paused until you choose.`
          : "Nothing public matched this person, and the company name alone is too ambiguous to research safely. Start a new run with the company website or LinkedIn URL, or proceed anyway (the draft will be flagged as unverified)."}
      </p>
      <div className="mt-3 grid gap-2">
        {candidates.map((c) => (
          <button
            key={c.id}
            disabled={busy}
            onClick={() => pick({ candidate_id: c.id })}
            className="rounded-lg border border-amber-200 bg-white p-3 text-left hover:border-amber-500 disabled:opacity-50"
          >
            <div className="flex items-baseline justify-between">
              <div className="font-medium text-stone-900">
                {c.full_name} · {c.title} · {c.company}
              </div>
              <span className="text-xs tabular-nums text-stone-500">{Math.round(c.confidence * 100)}%</span>
            </div>
            <div className="text-xs text-stone-500">
              {c.location} {c.company_domain && `· ${c.company_domain}`}
            </div>
            <div className="mt-1 text-sm text-stone-700">{c.evidence}</div>
          </button>
        ))}
        <button disabled={busy} onClick={() => pick({ use_input: true })} className="text-left text-sm text-amber-900 underline">
          {candidates.length ? "None of these: proceed with the details I entered" : "Proceed with the details I entered (unverified)"}
        </button>
      </div>
    </div>
  );
}
