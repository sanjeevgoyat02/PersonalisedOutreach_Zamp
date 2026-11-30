import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import type { ImportPreview } from "../types";

const MAX_ROWS = 25;

function readFile(file: File, as: "text" | "base64"): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onerror = () => reject(new Error("Couldn't read the file"));
    r.onload = () => {
      const result = String(r.result ?? "");
      resolve(as === "text" ? result : result.slice(result.indexOf(",") + 1)); // strip "data:...;base64,"
    };
    if (as === "text") r.readAsText(file);
    else r.readAsDataURL(file);
  });
}

/** Upload a CSV lead list or a PDF → preview with code-checked rows → confirm → a batch of live runs. */
export function BulkImport({ kind }: { kind: "csv" | "pdf" }) {
  const nav = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [picked, setPicked] = useState<Record<number, boolean>>({});
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState<"" | "reading" | "starting">("");
  const [error, setError] = useState<string | null>(null);

  const load = async (f: File) => {
    setFile(f);
    setPreview(null);
    setError(null);
    setBusy("reading");
    try {
      const p =
        kind === "csv"
          ? await api.importCsv(await readFile(f, "text"), f.name)
          : await api.importPdf(await readFile(f, "base64"), f.name);
      setPreview(p);
      setPicked(Object.fromEntries(p.rows.map((r) => [r.row, r.selected])));
      setLabel(f.name.replace(/\.(csv|pdf)$/i, ""));
    } catch (e) {
      setError((e as Error).message.replace(/^"|"$/g, ""));
    } finally {
      setBusy("");
    }
  };

  const chosen = preview ? preview.rows.filter((r) => picked[r.row] && !r.blocking) : [];

  const start = async () => {
    if (!chosen.length) return;
    setBusy("starting");
    setError(null);
    try {
      const { id } = await api.createBatch(label || "Upload", kind, chosen.map((r) => r.prospect));
      nav(`/?batch=${id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  };

  const help =
    kind === "csv"
      ? "A lead list exported from your CRM, a spreadsheet or an event tool. Needs a name column (or First/Last name) and a company column; title, website, LinkedIn and notes are used if present."
      : "A prospect list, event attendee list, or a LinkedIn profile saved as PDF. The AI reads the people out of it; code only accepts names that actually appear in the PDF text.";

  return (
    <div className="space-y-4">
      <p className="text-sm text-stone-500">{help}</p>

      <div
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          const f = e.dataTransfer.files?.[0];
          if (f) load(f);
        }}
        className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-stone-300 bg-stone-50 px-6 py-8 text-center hover:border-stone-500"
      >
        <input
          ref={inputRef}
          type="file"
          accept={kind === "csv" ? ".csv,text/csv" : ".pdf,application/pdf"}
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) load(f);
            e.target.value = "";
          }}
        />
        <div className="text-sm font-medium text-stone-800">
          {busy === "reading" ? (kind === "pdf" ? "Reading the PDF…" : "Reading the CSV…") : file ? file.name : `Drop a .${kind} file here, or click to choose`}
        </div>
        <div className="mt-1 text-xs text-stone-500">
          Up to {MAX_ROWS} prospects. Nothing is researched until you confirm.
          {" "}Try <span className="font-mono">samples/{kind === "csv" ? "prospects.csv" : "prospect_list.pdf"}</span> in the repo.
        </div>
      </div>

      {error && <div className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</div>}

      {preview && (
        <>
          {preview.notes.length > 0 && (
            <ul className="space-y-1 rounded-lg bg-stone-100 px-3 py-2 text-xs text-stone-700">
              {preview.notes.map((n, i) => (
                <li key={i}>{n}</li>
              ))}
            </ul>
          )}
          <div className="overflow-x-auto rounded-xl border border-stone-200">
            <table className="w-full text-left text-sm">
              <thead className="bg-stone-50 text-xs uppercase tracking-wide text-stone-400">
                <tr>
                  <th className="w-10 px-3 py-2" />
                  <th className="px-3 py-2 font-medium">Prospect</th>
                  <th className="px-3 py-2 font-medium">Checks</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {preview.rows.map((r) => (
                  <tr key={r.row} className={r.blocking ? "bg-rose-50/40" : !picked[r.row] ? "opacity-60" : ""}>
                    <td className="px-3 py-2 align-top">
                      <input
                        type="checkbox"
                        disabled={r.blocking}
                        checked={!!picked[r.row] && !r.blocking}
                        onChange={(e) => setPicked({ ...picked, [r.row]: e.target.checked })}
                        aria-label={`Include row ${r.row}`}
                      />
                    </td>
                    <td className="px-3 py-2 align-top">
                      <div className="font-medium">{r.prospect.full_name || <span className="text-stone-400">(no name)</span>}</div>
                      <div className="text-xs text-stone-500">
                        {[r.prospect.title, r.prospect.company || "(no company)", r.prospect.company_domain].filter(Boolean).join(" · ")}
                      </div>
                    </td>
                    <td className="px-3 py-2 align-top text-xs">
                      {r.issues.length === 0 ? (
                        <span className="text-emerald-700">✓ ready</span>
                      ) : (
                        r.issues.map((i) => (
                          <div key={i} className={r.blocking ? "text-rose-700" : "text-amber-700"}>
                            {r.blocking ? "✕" : "!"} {i}
                          </div>
                        ))
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-end justify-between gap-3 border-t border-stone-100 pt-4">
            <label className="text-sm font-medium">
              Batch name
              <input
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                className="mt-1 block w-64 rounded-lg border border-stone-200 px-3 py-2 text-sm"
              />
            </label>
            <button
              onClick={start}
              disabled={!chosen.length || busy !== ""}
              className="rounded-lg bg-stone-900 px-5 py-2 text-sm font-medium text-white hover:bg-stone-700 disabled:opacity-50"
            >
              {busy === "starting" ? "Starting…" : `Research ${chosen.length} prospect${chosen.length === 1 ? "" : "s"}`}
            </button>
          </div>
          <p className="text-xs text-stone-500">
            Runs queue and pace themselves under the AI provider's rate limit; follow them on the dashboard.
          </p>
        </>
      )}
    </div>
  );
}
