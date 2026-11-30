import type { Batch, DemoProspect, ImportPreview, Prospect, Run, RunSummary, StageMeta } from "./types";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(detail.detail ? JSON.stringify(detail.detail) : `${res.status} ${res.statusText}`);
  }
  return res.json();
}

export const api = {
  health: () => req<{ ok: boolean; llm_provider: string; has_api_key: boolean }>("/health"),
  stages: () => req<StageMeta[]>("/stages"),
  demoProspects: () => req<DemoProspect[]>("/demo-prospects"),
  stats: () => req<Record<string, any>>("/stats"),
  importCsv: (text: string, filename?: string) =>
    req<ImportPreview>("/import/csv", { method: "POST", body: JSON.stringify({ text, filename }) }),
  importPdf: (data_base64: string, filename?: string) =>
    req<ImportPreview>("/import/pdf", { method: "POST", body: JSON.stringify({ data_base64, filename }) }),
  createBatch: (label: string, source: "csv" | "pdf", prospects: Partial<Prospect>[]) =>
    req<{ id: string; run_ids: string[] }>("/batches", { method: "POST", body: JSON.stringify({ label, source, prospects }) }),
  listBatches: () => req<Batch[]>("/batches"),
  listRuns: (params: { status?: string; q?: string; batch?: string } = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][]);
    return req<RunSummary[]>(`/runs?${qs}`);
  },
  getRun: (id: string) => req<Run>(`/runs/${id}`),
  createRun: (p: Prospect) => req<{ id: string }>("/runs", { method: "POST", body: JSON.stringify(p) }),
  resolve: (id: string, body: { candidate_id?: string; use_input?: boolean }) =>
    req(`/runs/${id}/resolve`, { method: "POST", body: JSON.stringify(body) }),
  review: (id: string, body: { action: "approve" | "reject"; subject?: string; body?: string; note?: string }) =>
    req(`/runs/${id}/review`, { method: "POST", body: JSON.stringify(body) }),
  regenerate: (id: string, body: { hook_index?: number; instruction?: string }) =>
    req(`/runs/${id}/regenerate`, { method: "POST", body: JSON.stringify(body) }),
  eventsUrl: (id: string) => `/api/runs/${id}/events`,
};
