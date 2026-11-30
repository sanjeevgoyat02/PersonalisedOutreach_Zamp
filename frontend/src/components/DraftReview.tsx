import { useEffect, useState } from "react";
import { api } from "../api";
import type { Run } from "../types";
import { Card } from "./ui";

/** Human-in-the-loop: edit, approve (copy), reject, or regenerate. Nothing is ever sent from here. */
export function DraftReview({ run, onChange }: { run: Run; onChange: () => void }) {
  const draft = run.state.draft!;
  const review = run.state.review;
  const alts = run.state.hook_choice?.alternatives ?? [];
  const [subject, setSubject] = useState(draft.subject_lines[0] ?? "");
  const [body, setBody] = useState(draft.body);
  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const editable = run.status === "awaiting_review";

  useEffect(() => {
    setSubject(review?.final_subject ?? draft.subject_lines[0] ?? "");
    setBody(review?.final_body ?? draft.body);
  }, [draft.body, draft.subject_lines, review?.final_body, review?.final_subject]);

  const act = async (fn: () => Promise<unknown>, done?: string) => {
    setBusy(true);
    setNotice(null);
    try {
      await fn();
      if (done) setNotice({ kind: "ok", text: done });
      onChange();
    } catch (e) {
      setNotice({ kind: "error", text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const approve = () =>
    act(async () => {
      await api.review(run.id, { action: "approve", subject, body });
      await navigator.clipboard?.writeText(`Subject: ${subject}\n\n${body}`).catch(() => {});
    }, "Approved and copied to your clipboard. Nothing was sent — paste it into your email client.");

  return (
    <Card
      title="Draft"
      right={<span className="text-xs text-stone-500">{body.split(/\s+/).filter(Boolean).length} words</span>}
    >
      <div className="space-y-3">
        <div>
          <label className="text-xs font-medium text-stone-500">Subject</label>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {draft.subject_lines.map((s) => (
              <button
                key={s}
                disabled={!editable}
                onClick={() => setSubject(s)}
                className={`rounded-full border px-2.5 py-0.5 text-xs ${s === subject ? "border-stone-800 bg-stone-800 text-white" : "border-stone-200 text-stone-600 hover:border-stone-400"}`}
              >
                {s}
              </button>
            ))}
          </div>
          <input
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            disabled={!editable}
            className="mt-2 w-full rounded-lg border border-stone-200 px-3 py-2 text-sm disabled:bg-stone-50"
          />
        </div>
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          disabled={!editable}
          rows={Math.max(8, body.split("\n").reduce((n, line) => n + Math.max(1, Math.ceil(line.length / 95)), 1))}
          className="w-full rounded-lg border border-stone-200 px-3 py-2 font-[inherit] text-sm leading-6 disabled:bg-stone-50"
        />
        {draft.rep_notes && (
          <div className="rounded-lg bg-stone-100 px-3 py-2 text-xs text-stone-700">
            <span className="font-semibold">Note for you: </span>
            {draft.rep_notes}
          </div>
        )}

        {notice && (
          <div
            role="status"
            className={`rounded-lg px-3 py-2 text-sm ${notice.kind === "ok" ? "bg-emerald-50 text-emerald-800" : "bg-rose-50 text-rose-800"}`}
          >
            {notice.text}
          </div>
        )}

        {editable ? (
          <>
            <div className="flex flex-wrap gap-2">
              <button disabled={busy} onClick={approve} className="rounded-lg bg-stone-900 px-4 py-2 text-sm font-medium text-white hover:bg-stone-700 disabled:opacity-50">
                Approve & copy
              </button>
              <button
                disabled={busy}
                onClick={() => act(() => api.review(run.id, { action: "reject" }), "Rejected. You can still regenerate it.")}
                className="rounded-lg border border-stone-300 px-4 py-2 text-sm text-stone-700 hover:bg-stone-50 disabled:opacity-50"
              >
                Reject
              </button>
            </div>
            <div className="flex gap-2 border-t border-stone-100 pt-3">
              <input
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
                placeholder="Regenerate with an instruction, e.g. 'shorter, less formal'"
                className="flex-1 rounded-lg border border-stone-200 px-3 py-1.5 text-sm"
              />
              <button
                disabled={busy}
                onClick={() => act(() => api.regenerate(run.id, { instruction: instruction || undefined }), "Rewriting the draft…")}
                className="rounded-lg border border-stone-300 px-3 py-1.5 text-sm hover:bg-stone-50 disabled:opacity-50"
              >
                Regenerate
              </button>
            </div>
            {alts.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-xs font-medium text-stone-500">Or try a different angle</div>
                {alts.map((h, i) => (
                  <button
                    key={i}
                    disabled={busy}
                    onClick={() => act(() => api.regenerate(run.id, { hook_index: i }), "Rewriting with this angle…")}
                    className="block w-full rounded-lg border border-dashed border-stone-300 px-3 py-2 text-left text-sm text-stone-700 hover:border-stone-500"
                  >
                    <span className="mr-2 rounded bg-stone-100 px-1.5 text-[10px] uppercase text-stone-500">{h.personalisation_level}</span>
                    {h.angle}
                  </button>
                ))}
              </div>
            )}
          </>
        ) : (
          review && (
            <div className="text-sm text-stone-600">
              {review.action === "approve" ? "Approved" : "Rejected"}
              {review.edited ? " with edits" : ""}. Nothing was sent; this is a draft for you to send yourself.
            </div>
          )
        )}
      </div>
    </Card>
  );
}
