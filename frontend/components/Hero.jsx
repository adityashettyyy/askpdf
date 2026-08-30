export default function Hero({ documentsCount, onAskClick }) {
  return (
    <section className="px-8 md:px-16 py-20 md:py-28 grid md:grid-cols-2 gap-12 items-center">
      <div>
        <h1 className="font-display italic text-4xl md:text-[52px] leading-[1.1] text-navy">
          Ask your documents
          <br />
          anything.
        </h1>
        <p className="text-ink-soft text-base mt-6 max-w-md leading-relaxed">
          Upload contracts, policies, or reports. AskPDF retrieves across all of them,
          cross-checks its own answer against the source text, and shows you exactly
          what it found.
        </p>
        <button
          onClick={onAskClick}
          className="mt-8 bg-ink text-white text-sm px-7 py-3.5 rounded-full hover:bg-navy transition-colors"
        >
          Ask a question
        </button>
        <p className="text-ink-faint text-xs mt-4">
          {documentsCount > 0
            ? `${documentsCount} document${documentsCount === 1 ? "" : "s"} ready to search`
            : "No documents yet — add one below to get started"}
        </p>
      </div>

      <div className="hidden md:flex items-center justify-center">
        <div className="w-full aspect-[4/3] rounded-3xl bg-sage-soft flex flex-col items-center justify-center gap-3 p-10">
          <div className="w-full h-2.5 rounded-full bg-white/70" />
          <div className="w-4/5 h-2.5 rounded-full bg-white/70 self-start" />
          <div className="w-full h-2.5 rounded-full bg-white/70" />
          <div className="w-3/5 h-2.5 rounded-full bg-white/70 self-start" />
          <div className="mt-4 text-sage text-xs font-mono tracking-wide">retrieve → rerank → verify</div>
        </div>
      </div>
    </section>
  );
}
