"use client";

import { forwardRef, useState } from "react";
import { streamQuery } from "@/lib/api";
import TraceStep from "./TraceStep";
import VerdictStamp from "./VerdictStamp";
import MarkdownAnswer from "./MarkdownAnswer";

const Console = forwardRef(function Console({ onResult, docIds = [], scopeLabel }, ref) {
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [trace, setTrace] = useState([]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    const q = question.trim();
    if (!q || asking) return;

    setAsking(true);
    setTrace([]);
    setResult(null);
    setError(null);
    onResult(null);

    try {
      await streamQuery(q, (event) => {
        if (event.stage === "done") {
          setResult(event);
          onResult(event);
        } else {
          setTrace((prev) => [...prev, event]);
        }
      }, docIds);
    } catch (err) {
      setError(err.message);
    } finally {
      setAsking(false);
    }
  }

  return (
    <section ref={ref} className="px-8 md:px-16 py-16 border-t border-line">
      <div className="max-w-3xl mx-auto">
        <h2 className="font-display italic text-2xl text-navy text-center mb-8">Ask a question</h2>

        {scopeLabel && <p className="text-xs text-ink-faint text-center -mt-4 mb-6">{scopeLabel}</p>}

        <form onSubmit={handleSubmit} className="flex flex-col sm:flex-row gap-3">
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSubmit(e);
              }
            }}
            aria-label="Your question"
            placeholder="e.g. “Compare the termination notice periods across my contracts.”"
            rows={1}
            className="flex-1 resize-none border border-line rounded-full px-6 py-3.5 text-sm bg-surface focus:outline-none focus:ring-2 focus:ring-navy/30 focus:border-navy/40"
          />
          <button
            type="submit"
            disabled={asking}
            className="bg-ink text-white text-sm px-7 py-3.5 rounded-full hover:bg-navy transition-colors disabled:opacity-50 disabled:cursor-progress whitespace-nowrap"
          >
            {asking ? "Working…" : "Ask"}
          </button>
        </form>

        {error && <p className="text-rust text-sm mt-6 text-center">{error}</p>}

        {trace.length > 0 && (
          <div className="mt-10 divide-y divide-line">
            {trace.map((event, i) => (
              <TraceStep key={i} event={event} />
            ))}
          </div>
        )}

        {result && (
          <div className="mt-10 pt-8 border-t border-line">
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-display italic text-lg text-navy">Answer</h3>
              <VerdictStamp verdict={result.verdict.verdict} />
            </div>
            <MarkdownAnswer text={result.answer} />
            {result.verdict.flagged?.length > 0 && (
              <details className="mt-4 text-sm">
                <summary className="cursor-pointer text-rust">
                  {result.verdict.flagged.length} claim{result.verdict.flagged.length > 1 ? "s" : ""} not supported by the sources
                </summary>
                <ul className="list-disc pl-5 mt-2 space-y-1 text-ink-soft">
                  {result.verdict.flagged.map((c, i) => (
                    <li key={i}>{c}</li>
                  ))}
                </ul>
              </details>
            )}
            <p className="text-xs text-ink-faint mt-4">
              {result.latency_ms}ms · {result.verdict.supported ?? "–"}/{result.verdict.total ?? "–"} claims supported (
              {result.verdict.method}) · {result.sub_queries.length} retrieval pass
              {result.sub_queries.length > 1 ? "es" : ""}
            </p>
          </div>
        )}
      </div>
    </section>
  );
});

export default Console;