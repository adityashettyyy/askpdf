const STAGE_LABELS = {
  planning: "Plan",
  planned: "Plan",
  retrieving: "Retrieve",
  retrieved: "Retrieve",
  reranked: "Rerank",
  generating: "Generate",
  synthesizing: "Synthesize",
  verifying: "Verify",
};

export default function TraceStep({ event }) {
  const label = STAGE_LABELS[event.stage] || event.stage;

  return (
    <div className="flex gap-4 py-2.5 animate-rise reduce-motion-safe">
      <span className="w-20 shrink-0 text-xs text-ink-faint pt-0.5">{label}</span>
      <div className="flex-1 border-l border-line pl-4">
        <p className="text-sm text-ink">{event.detail}</p>

        {event.sub_queries && event.sub_queries.length > 1 && (
          <ul className="mt-1.5 text-xs text-ink-soft space-y-0.5">
            {event.sub_queries.map((q, i) => (
              <li key={i}>— {q}</li>
            ))}
          </ul>
        )}

        {event.sources && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {event.sources.map((s, i) => (
              <span key={i} className="text-xs text-ink-faint bg-bg rounded-full px-2.5 py-0.5 border border-line">
                {s.doc_title} #{s.chunk_index}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
