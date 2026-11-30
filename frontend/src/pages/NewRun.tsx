import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { BulkImport } from "../components/BulkImport";
import type { DemoProspect, Prospect } from "../types";

const EMPTY: Prospect = { full_name: "", company: "", title: "", company_domain: "", linkedin_url: "", rep_notes: "", channel: "email" };

export function NewRun() {
  const nav = useNavigate();
  const [form, setForm] = useState<Prospect>(EMPTY);
  const [demos, setDemos] = useState<DemoProspect[]>([]);
  const [health, setHealth] = useState<{ llm_provider: string; has_api_key: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"one" | "csv" | "pdf">("one");

  useEffect(() => {
    api.demoProspects().then(setDemos);
    api.health().then(setHealth);
  }, []);

  const set = (k: keyof Prospect) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setForm({ ...form, [k]: e.target.value });

  const submit = async (p: Prospect) => {
    setBusy(true);
    setError(null);
    try {
      const clean = Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) as unknown as Prospect;
      const { id } = await api.createRun(clean);
      nav(`/runs/${id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  const input = "mt-1 w-full rounded-lg border border-stone-200 px-3 py-2 text-sm focus:border-stone-500 focus:outline-none";

  return (
    <div className="mx-auto grid max-w-6xl items-start gap-8 px-6 py-8 lg:grid-cols-[1fr_380px]">
      <section className="rounded-xl border border-stone-200 bg-white p-6">
        <div className="mb-4">
          <h1 className="text-lg font-semibold">New prospect</h1>
          <p className="text-sm text-stone-500">Name a target, or upload a list. Hookline researches each one, picks the hook, and drafts a message for you to review. Nothing is sent.</p>
        </div>
        <div className="mb-5 flex gap-1 rounded-lg bg-stone-100 p-1 text-sm" role="tablist">
          {([["one", "One prospect (form)"], ["csv", "Upload CSV list"], ["pdf", "Upload PDF"]] as const).map(([k, l]) => (
            <button
              key={k}
              role="tab"
              aria-selected={tab === k}
              onClick={() => setTab(k)}
              className={`flex-1 rounded-md px-3 py-1.5 ${tab === k ? "bg-white font-medium text-stone-900 shadow-sm" : "text-stone-600 hover:text-stone-900"}`}
            >
              {l}
            </button>
          ))}
        </div>
        {tab !== "one" ? (
          <BulkImport key={tab} kind={tab} />
        ) : (
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(form);
        }}
        className="space-y-4"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm font-medium">Full name *<input required value={form.full_name} onChange={set("full_name")} className={input} /></label>
          <label className="text-sm font-medium">Company *<input required value={form.company} onChange={set("company")} className={input} /></label>
          <label className="text-sm font-medium">Title<input value={form.title ?? ""} onChange={set("title")} className={input} /></label>
          <label className="text-sm font-medium">Company domain<input value={form.company_domain ?? ""} onChange={set("company_domain")} placeholder="acme.com" className={input} /></label>
        </div>
        <label className="block text-sm font-medium">LinkedIn URL<input value={form.linkedin_url ?? ""} onChange={set("linkedin_url")} className={input} /></label>
        <label className="block text-sm font-medium">
          Your notes <span className="font-normal text-stone-400">(anything you know: mutual contact, past convo, their stack)</span>
          <textarea value={form.rep_notes ?? ""} onChange={set("rep_notes")} rows={3} className={input} />
        </label>
        <div className="flex items-center justify-between border-t border-stone-100 pt-4">
          <p className="text-xs text-stone-500">
            {health
              ? health.has_api_key
                ? `Live research via public news search · ${health.llm_provider === "gemini" ? "Gemini" : "Claude"}`
                : `No API key configured for ${health.llm_provider}: runs will fail`
              : "\u00a0"}
          </p>
          <button disabled={busy} className="rounded-lg bg-stone-900 px-5 py-2 text-sm font-medium text-white hover:bg-stone-700 disabled:opacity-50">
            {busy ? "Starting…" : "Run"}
          </button>
        </div>
        {error && <p className="text-sm text-rose-700">{error}</p>}
      </form>
        )}
      </section>

      <aside>
        <h2 className="mb-2 text-sm font-semibold text-stone-700">Demo prospects</h2>
        <p className="mb-2 text-xs text-stone-500">Real, public people. Each run does live research.</p>
        <div className="space-y-2">
          {demos.map((s) => (
            <div key={s.id} className="rounded-xl border border-stone-200 bg-white p-3">
              <div className="text-sm font-medium">{s.label}</div>
              <div className="text-xs text-stone-500">
                {s.prospect.full_name} · {s.prospect.title} · {s.prospect.company}
              </div>
              {s.expect && <p className="mt-1 text-xs text-stone-600">{s.expect}</p>}
              <div className="mt-2 flex gap-2">
                <button disabled={busy} onClick={() => submit(s.prospect)} className="rounded-md bg-stone-900 px-2.5 py-1 text-xs text-white disabled:opacity-50">Run</button>
                <button onClick={() => { setTab("one"); setForm({ ...EMPTY, ...s.prospect }); }} className="rounded-md border border-stone-200 px-2.5 py-1 text-xs">Fill form</button>
              </div>
            </div>
          ))}
        </div>
      </aside>
    </div>
  );
}
