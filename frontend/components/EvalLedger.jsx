"use client";

import { useEffect, useState } from "react";
import {
  listDocuments,
  listEvalSets,
  runEval,
  getEvalResults,
  getEvalHistory,
  generateEvalCandidates,
  saveCustomEvalSet,
  deleteEvalSet,
  loadSampleCorpus,
} from "@/lib/api";

const METRIC_LABEL = {
  mrr: "MRR (evidence rank)",
  retrieval_precision_at_5_before_rerank: "Recall@5 (before rerank)",
  retrieval_precision_at_5_after_rerank: "Recall@5 (after rerank)",
  verified_rate: "Verified rate",
};

function Sparkline({ history, metric }) {
  const values = history.map((h) => h[metric] ?? 0);
  if (values.length < 2) return null;
  const w = 160, h = 32, pad = 3;
  const min = Math.min(...values), max = Math.max(...values);
  const range = max - min || 1;
  const points = values
    .map((v, i) => {
      const x = pad + (i / (values.length - 1)) * (w - pad * 2);
      const y = h - pad - ((v - min) / range) * (h - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg width={w} height={h} className="overflow-visible">
      <polyline points={points} fill="none" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

function Stat({ label, value, sub }) {
  return (
    <div className="text-center px-4">
      <div className="font-display italic text-4xl text-navy">{value}</div>
      <div className="text-sm text-ink mt-1">{label}</div>
      <div className="text-xs text-ink-faint mt-0.5">{sub}</div>
    </div>
  );
}

const VERDICT_COLOR = {
  verified: "text-sage",
  partially_supported: "text-clay",
  unsupported: "text-rust",
  unverified: "text-rust",
};

export default function EvalLedger() {
  const [evalSets, setEvalSets] = useState([]);
  const [selectedId, setSelectedId] = useState("sample");
  const [report, setReport] = useState(null);
  const [history, setHistory] = useState([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);
  const [loadingSample, setLoadingSample] = useState(false);

  // "Build your own" panel
  const [builderOpen, setBuilderOpen] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [selectedDocIds, setSelectedDocIds] = useState(new Set());
  const [candidates, setCandidates] = useState(null);
  const [generating, setGenerating] = useState(false);
  const [setName, setSetName] = useState("");
  const [saving, setSaving] = useState(false);

  async function refreshSets() {
    const [sets, docs] = await Promise.all([listEvalSets(), listDocuments()]);
    setEvalSets(sets);
    setDocuments(docs);
    return sets;
  }

  useEffect(() => {
    refreshSets();
  }, []);

  useEffect(() => {
    setReport(null);
    setHistory([]);
    setError(null);
    getEvalResults(selectedId).then((r) => {
      if (!r.error) setReport(r);
    });
    getEvalHistory(selectedId).then((h) => setHistory(Array.isArray(h) ? h : []));
  }, [selectedId]);

  const selectedSet = evalSets.find((s) => s.id === selectedId);

  async function handleLoadSample() {
    setLoadingSample(true);
    try {
      await loadSampleCorpus();
      await refreshSets();
    } finally {
      setLoadingSample(false);
    }
  }

  async function handleRun() {
    setRunning(true);
    setError(null);
    try {
      const r = await runEval(selectedId);
      if (r.error) setError(r.error);
      else {
        setReport(r);
        getEvalHistory(selectedId).then((h) => setHistory(Array.isArray(h) ? h : []));
      }
    } finally {
      setRunning(false);
    }
  }

  function toggleDoc(id) {
    setSelectedDocIds((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  async function handleGenerate() {
    setGenerating(true);
    setError(null);
    try {
      const docIds = selectedDocIds.size > 0 ? Array.from(selectedDocIds) : null;
      const { candidates: drafts, skipped } = await generateEvalCandidates(docIds);
      setCandidates(drafts);

      if (drafts.length === 0 && documents.length === 0) {
        setError("No documents to generate questions from - upload something on the Desk tab first.");
      } else if (drafts.length === 0 && skipped.length > 0) {
        // Every attempt failed - this is diagnosable, so show the actual
        // reason rather than a dead-end "couldn't generate" message.
        const reasons = [...new Set(skipped.map((s) => s.reason))];
        setError(`Couldn't draft any questions — ${skipped.length} attempt(s) failed: ${reasons.join(" · ")}`);
      } else if (drafts.length === 0) {
        setError("Couldn't draft any questions from the selected documents.");
      } else if (skipped.length > 0) {
        const reasons = [...new Set(skipped.map((s) => s.reason))];
        setError(`Drafted ${drafts.length} question(s); ${skipped.length} skipped: ${reasons.join(" · ")}`);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setGenerating(false);
    }
  }

  function updateCandidate(i, field, value) {
    setCandidates((prev) => prev.map((c, idx) => (idx === i ? { ...c, [field]: value } : c)));
  }

  function removeCandidate(i) {
    setCandidates((prev) => prev.filter((_, idx) => idx !== i));
  }

  async function handleSave() {
    if (!setName.trim() || !candidates || candidates.length === 0) return;
    setSaving(true);
    setError(null);
    try {
      const saved = await saveCustomEvalSet(setName, candidates);
      const sets = await refreshSets();
      setSelectedId(saved.id);
      setBuilderOpen(false);
      setCandidates(null);
      setSetName("");
      setSelectedDocIds(new Set());
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteSet(id) {
    await deleteEvalSet(id);
    if (selectedId === id) setSelectedId("sample");
    await refreshSets();
  }

  const s = report?.summary;

  function downloadReport() {
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `askpdf-eval-${selectedId}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="px-8 md:px-16 py-16">
      <div className="mb-10">
        <h2 className="font-display italic text-3xl text-navy">Eval Ledger</h2>
        <p className="text-ink-soft text-sm mt-2 max-w-lg">
          Runs a labeled QA set against the live pipeline and measures it — not a claim, a number.
          The built-in benchmark uses fixed sample documents; you can also build your own set from
          whatever's on your Shelf.
        </p>
      </div>

      {/* Eval set picker */}
      <div className="flex flex-wrap gap-2 mb-8">
        {evalSets.map((set) => (
          <div key={set.id} className="relative group">
            <button
              onClick={() => setSelectedId(set.id)}
              className={`text-sm px-4 py-2 rounded-full border transition-colors ${selectedId === set.id
                  ? "bg-ink text-white border-ink"
                  : "border-line text-ink-soft hover:border-navy/30"
                } ${!set.loaded ? "opacity-60" : ""}`}
            >
              {set.name}
              <span className="text-xs opacity-70 ml-1.5">({set.num_questions})</span>
              {!set.loaded && <span className="text-xs ml-1.5">· needs docs</span>}
            </button>
            {set.kind === "custom" && (
              <button
                onClick={() => handleDeleteSet(set.id)}
                title="Delete this evaluation set"
                className="absolute -top-1.5 -right-1.5 w-4 h-4 rounded-full bg-rust text-white text-[10px] leading-4 opacity-0 group-hover:opacity-100 transition-opacity"
              >
                ×
              </button>
            )}
          </div>
        ))}
        <button
          onClick={() => setBuilderOpen((v) => !v)}
          className="text-sm px-4 py-2 rounded-full border border-dashed border-line text-ink-faint hover:border-navy/40 hover:text-navy transition-colors"
        >
          {builderOpen ? "Close builder" : "+ Build my own set"}
        </button>
      </div>

      {selectedSet && !selectedSet.loaded && (
        <div className="mb-8 bg-clay-soft border border-clay/30 rounded-xl p-4 flex items-center justify-between gap-4 flex-wrap">
          <p className="text-sm text-ink">
            {selectedSet.kind === "sample"
              ? `This benchmark needs: ${selectedSet.missing_documents.join(", ")}.`
              : `This set references documents that aren't loaded: ${selectedSet.missing_documents.join(", ")}.`}
          </p>
          {selectedSet.kind === "sample" && (
            <button
              onClick={handleLoadSample}
              disabled={loadingSample}
              className="bg-ink text-white text-xs px-4 py-2 rounded-full hover:bg-navy transition-colors disabled:opacity-50 whitespace-nowrap"
            >
              {loadingSample ? "Loading…" : "Load Sample Benchmark"}
            </button>
          )}
        </div>
      )}

      {/* Builder panel */}
      {builderOpen && (
        <div className="mb-10 border border-line rounded-2xl p-6 bg-surface">
          <h3 className="font-display italic text-xl text-navy mb-1">Build an evaluation set</h3>
          <p className="text-ink-soft text-sm mb-5">
            Pick documents, draft candidate questions (up to 8 per document), then review and edit
            before saving. Make vague questions specific, and keep the evidence snippet an exact quote.
            Nothing here is treated as ground truth until you save it.
          </p>

          {documents.length === 0 ? (
            <p className="text-sm text-ink-faint">Upload documents on the Desk tab first.</p>
          ) : (
            <>
              <div className="flex flex-wrap gap-2 mb-4">
                {documents.map((doc) => (
                  <button
                    key={doc.id}
                    onClick={() => toggleDoc(doc.id)}
                    className={`text-xs px-3 py-1.5 rounded-full border transition-colors ${selectedDocIds.has(doc.id)
                        ? "bg-navy text-white border-navy"
                        : "border-line text-ink-soft hover:border-navy/30"
                      }`}
                  >
                    {doc.title}
                  </button>
                ))}
              </div>
              <p className="text-xs text-ink-faint mb-4">
                {selectedDocIds.size === 0 ? "None selected — will use every loaded document." : `${selectedDocIds.size} selected.`}
              </p>

              <button
                onClick={handleGenerate}
                disabled={generating}
                className="bg-ink text-white text-sm px-6 py-3 rounded-full hover:bg-navy transition-colors disabled:opacity-50"
              >
                {generating ? "Drafting…" : "Generate questions"}
              </button>
            </>
          )}

          {candidates && candidates.length > 0 && (
            <div className="mt-6 space-y-4">
              {candidates.map((c, i) => (
                <div key={i} className="border border-line rounded-xl p-4">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs text-navy font-medium">{c.doc_title} · #{c.chunk_index}</span>
                    <button onClick={() => removeCandidate(i)} className="text-xs text-ink-faint hover:text-rust">
                      Remove
                    </button>
                  </div>
                  <label className="block text-xs text-ink-faint mb-1">Question</label>
                  <textarea
                    value={c.question}
                    onChange={(e) => updateCandidate(i, "question", e.target.value)}
                    rows={2}
                    className="w-full border border-line rounded-lg px-3 py-2 text-sm mb-2 focus:outline-none focus:ring-2 focus:ring-navy/20"
                  />
                  <label className="block text-xs text-ink-faint mb-1">Evidence snippet (must appear in the source)</label>
                  <textarea
                    value={c.expected_source_contains}
                    onChange={(e) => updateCandidate(i, "expected_source_contains", e.target.value)}
                    rows={2}
                    className="w-full border border-line rounded-lg px-3 py-2 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-navy/20"
                  />
                </div>
              ))}

              <div className="flex flex-col sm:flex-row gap-3 pt-2">
                <input
                  value={setName}
                  onChange={(e) => setSetName(e.target.value)}
                  placeholder="Name this evaluation set, e.g. “My Contracts”"
                  className="flex-1 border border-line rounded-full px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-navy/20"
                />
                <button
                  onClick={handleSave}
                  disabled={saving || !setName.trim()}
                  className="bg-ink text-white text-sm px-6 py-2.5 rounded-full hover:bg-navy transition-colors disabled:opacity-50 whitespace-nowrap"
                >
                  {saving ? "Saving…" : "Save evaluation set"}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {error && <p className="text-rust text-sm mb-8">{error}</p>}

      {/* Results for the selected set */}
      <div className="flex items-center justify-between mb-6">
        <span className="text-sm text-ink-soft">{selectedSet?.name || selectedId}</span>
        <div className="flex items-center gap-4">
        {report && (
          <button onClick={downloadReport} className="text-sm text-navy underline underline-offset-4 hover:text-ink">
            Download report
          </button>
        )}
        <button
          onClick={handleRun}
          disabled={running || !selectedSet?.loaded}
          className="bg-ink text-white text-sm px-7 py-3.5 rounded-full hover:bg-navy transition-colors disabled:opacity-50"
        >
          {running ? "Running…" : "Run eval"}
        </button>
        </div>
      </div>

      {report?.regressions?.length > 0 && (
        <div className="mb-8 bg-rust/10 border border-rust/30 rounded-xl p-4">
          <p className="text-sm text-rust font-medium mb-1.5">
            Regression vs. previous run of this set
          </p>
          <ul className="text-xs text-ink space-y-0.5">
            {report.regressions.map((r) => (
              <li key={r.metric}>
                {METRIC_LABEL[r.metric] || r.metric}: {(r.previous * 100).toFixed(0)}% → {(r.current * 100).toFixed(0)}%
                <span className="text-ink-faint"> ({(r.drop * 100).toFixed(0)}pp drop)</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {s && s.num_questions < 8 && (
        <p className="text-xs text-ink-faint mb-3">
          Small set: with {s.num_questions} question{s.num_questions === 1 ? "" : "s"}, each one moves every score by{" "}
          {(100 / s.num_questions).toFixed(0)} points. Build a set of 10+ for a stable measurement.
        </p>
      )}

      <div className="grid grid-cols-2 md:grid-cols-5 gap-6 mb-6 py-10 border-y border-line">
        <Stat label="Recall@5" sub="before reranking" value={s ? `${(s.retrieval_precision_at_5_before_rerank * 100).toFixed(0)}%` : "—"} />
        <Stat label="Recall@5" sub="after reranking" value={s ? `${(s.retrieval_precision_at_5_after_rerank * 100).toFixed(0)}%` : "—"} />
        <Stat label="MRR" sub="1.0 = evidence ranked first" value={s?.mrr != null ? s.mrr.toFixed(2) : "—"} />
        <Stat label="Verified" sub="faithfulness check" value={s ? `${(s.verified_rate * 100).toFixed(0)}%` : "—"} />
        <Stat label="Latency" sub="avg. end to end" value={s ? `${s.avg_latency_ms.toFixed(0)}ms` : "—"} />
      </div>

      {history.length >= 2 && (
        <div className="flex flex-wrap gap-8 mb-16 text-navy">
          {Object.keys(METRIC_LABEL).map((metric) => (
            <div key={metric}>
              <div className="text-xs text-ink-faint mb-1">{METRIC_LABEL[metric]} · last {history.length} runs</div>
              <Sparkline history={history} metric={metric} />
            </div>
          ))}
        </div>
      )}

      {!report ? (
        <p className="text-ink-faint text-sm">No eval run yet for this set.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-ink-faint">
                <th className="pb-3 font-normal">Question</th>
                <th className="pb-3 font-normal">Evidence rank</th>
                <th className="pb-3 font-normal">Pre-rerank</th>
                <th className="pb-3 font-normal">Post-rerank</th>
                <th className="pb-3 font-normal">Faithfulness</th>
                <th className="pb-3 font-normal">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {report.per_question.map((q) => (
                <tr key={q.id}>
                  <td className="py-3.5 pr-4 text-ink">
                    {q.question}
                    {q.expected_source_contains && (
                      <div className="text-xs text-ink-faint font-mono mt-1 break-words">
                        expects: “{q.expected_source_contains}”
                      </div>
                    )}
                  </td>
                  <td className="py-3.5 pr-4 text-ink-soft">
                    {q.evidence_rank ? `#${q.evidence_rank}` : q.evidence_rank === null ? "not found" : "—"}
                  </td>
                  <td className="py-3.5 pr-4">
                    <span className={q.retrieval_hit_before_rerank ? "text-sage" : "text-rust"}>
                      {q.retrieval_hit_before_rerank ? "hit" : "miss"}
                    </span>
                  </td>
                  <td className="py-3.5 pr-4">
                    <span className={q.retrieval_hit_after_rerank ? "text-sage" : "text-rust"}>
                      {q.retrieval_hit_after_rerank ? "hit" : "miss"}
                    </span>
                  </td>
                  <td className={`py-3.5 pr-4 ${VERDICT_COLOR[q.faithfulness_verdict.toLowerCase()] || "text-rust"}`}>
                    {q.faithfulness_verdict.replace(/_/g, " ").toLowerCase()}
                  </td>
                  <td className="py-3.5 text-ink-faint">{q.latency_ms.toFixed(0)}ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}