"use client";

import { useEffect, useState } from "react";
import { getTraces } from "@/lib/api";
import VerdictStamp from "./VerdictStamp";
import MarkdownAnswer from "./MarkdownAnswer";

export default function History({ refreshKey }) {
  const [traces, setTraces] = useState([]);
  const [openId, setOpenId] = useState(null);

  useEffect(() => {
    getTraces(10)
      .then((t) => setTraces(Array.isArray(t) ? t : []))
      .catch(() => setTraces([]));
  }, [refreshKey]);

  if (traces.length === 0) return null;

  return (
    <section className="px-8 md:px-16 py-16 border-t border-line">
      <h2 className="font-display italic text-2xl text-navy mb-2">Recent questions</h2>
      <p className="text-ink-soft text-sm mb-8">Every answer is logged with its sources and verdict.</p>

      <ul className="divide-y divide-line">
        {traces.map((t) => (
          <li key={t.id} className="py-3">
            <button
              onClick={() => setOpenId(openId === t.id ? null : t.id)}
              aria-expanded={openId === t.id}
              className="w-full flex items-center justify-between gap-4 text-left"
            >
              <span className="text-sm text-ink">{t.question}</span>
              <span className="flex items-center gap-3 shrink-0">
                <span className="text-xs text-ink-faint">{Math.round(t.latency_ms)}ms</span>
                <VerdictStamp verdict={t.verdict} />
              </span>
            </button>
            {openId === t.id && (
              <div className="mt-3 pl-4 border-l border-line">
                <MarkdownAnswer text={t.answer} />
                <p className="text-xs text-ink-faint mt-2">
                  {t.sources.length} source passage{t.sources.length === 1 ? "" : "s"} ·{" "}
                  {[...new Set(t.sources.map((s) => s.doc_title))].join(", ")}
                </p>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}