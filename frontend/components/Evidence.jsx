import EvidenceCard from "./EvidenceCard";

export default function Evidence({ sources }) {
  if (!sources || sources.length === 0) return null;

  return (
    <section className="px-8 md:px-16 py-16 border-t border-line">
      <h2 className="font-display italic text-2xl text-navy mb-2">Evidence</h2>
      <p className="text-ink-soft text-sm mb-10">
        Sources the answer actually drew on, ranked by the reranker. Hover a card for a quick
        preview, or click to read the full passage.
      </p>

      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {sources.map((s, i) => (
          <EvidenceCard key={i} source={s} />
        ))}
      </div>
    </section>
  );
}