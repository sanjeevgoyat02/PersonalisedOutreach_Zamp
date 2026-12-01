import type { Signal } from "../types";
import { Meter } from "./ui";

const SENS = {
  none: "",
  caution: "bg-amber-50 text-amber-800",
  avoid: "bg-rose-50 text-rose-800",
};

const domain = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
};

export function SignalsTable({ signals, hookIds }: { signals: Signal[]; hookIds: string[] }) {
  if (!signals.length) return <p className="text-sm text-stone-500">No signals.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[680px] table-fixed text-left text-sm">
        <colgroup>
          <col />
          <col className="w-28" />
          <col className="w-24" />
          <col className="w-28" />
          <col className="w-32" />
        </colgroup>
        <thead className="text-xs uppercase tracking-wide text-stone-400">
          <tr>
            <th className="py-2 pr-3 font-medium">Signal</th>
            <th className="py-2 pr-3 font-medium">Level</th>
            <th className="py-2 pr-3 font-medium">Date</th>
            <th className="py-2 pr-3 font-medium">Score</th>
            <th className="py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-stone-100">
          {signals.map((s) => (
            <tr key={s.id} className={s.eligible ? "" : "opacity-55"}>
              <td className="py-2.5 pr-3 align-top">
                <div className="flex items-start gap-2">
                  {hookIds.includes(s.id) && (
                    <span className="mt-0.5 rounded bg-violet-600 px-1.5 text-[10px] font-semibold text-white">HOOK</span>
                  )}
                  <div>
                    <div className="text-stone-800">{s.summary}</div>
                    <a
                      href={s.source_url}
                      target="_blank"
                      rel="noreferrer"
                      title={s.source_url}
                      className="mt-0.5 block break-words text-xs text-blue-700/80 hover:text-blue-800 hover:underline"
                    >
                      {s.source_title || s.source_url}
                      <span className="whitespace-nowrap text-stone-400"> · {domain(s.source_url)} ↗</span>
                    </a>
                    {s.rationale && <div className="mt-0.5 text-xs italic text-stone-500">{s.rationale}</div>}
                  </div>
                </div>
              </td>
              <td className="py-2.5 pr-3 align-top text-xs text-stone-600">
                {s.level}
                <div className="text-stone-400">{s.type.replace(/_/g, " ")}</div>
              </td>
              <td className="whitespace-nowrap py-2.5 pr-3 align-top text-xs tabular-nums text-stone-600">{s.published_date ?? "undated"}</td>
              <td className="py-2.5 pr-3 align-top">
                <Meter value={s.score} />
              </td>
              <td className="py-2.5 align-top text-xs">
                {s.eligible ? (
                  <span className="font-medium text-emerald-700">usable</span>
                ) : (
                  <span className="text-stone-600">{s.exclusion_reason}</span>
                )}
                {s.sensitivity !== "none" && (
                  <div className={`mt-1 inline-block rounded px-1.5 ${SENS[s.sensitivity]}`}>
                    {s.sensitivity === "avoid" ? "sensitive" : "handle with care"}
                  </div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
