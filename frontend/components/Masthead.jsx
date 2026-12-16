export default function Masthead({ status, activeTab, onTabChange }) {
  const llmEnabled = status?.llm_enabled;
  const known = status !== null;

  return (
    <header className="flex items-center justify-between gap-4 px-5 sm:px-8 md:px-16 py-5 md:py-6 border-b border-line">
      <span className="font-display italic text-xl text-navy">AskPDF</span>

      <nav className="flex items-center gap-5 sm:gap-10 text-sm text-ink-soft">
        <button
          onClick={() => onTabChange("desk")}
          className={activeTab === "desk" ? "text-ink" : "hover:text-ink transition-colors"}
        >
          Desk
        </button>
        <button
          onClick={() => onTabChange("ledger")}
          className={activeTab === "ledger" ? "text-ink" : "hover:text-ink transition-colors"}
        >
          Eval Ledger
        </button>
      </nav>

      <div className="flex items-center gap-2 text-xs text-ink-faint">
        <span
          className={`w-1.5 h-1.5 rounded-full ${!known ? "bg-ink-faint" : llmEnabled ? "bg-sage" : "bg-clay"}`}
        />
        <span className="hidden sm:inline">
          {!known ? "checking…" : llmEnabled ? "LLM connected" : "offline mode"}
        </span>
      </div>
    </header>
  );
}