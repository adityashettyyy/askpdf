"use client";

import { useRef, useState } from "react";
import { uploadDocument, deleteDocument, loadSampleCorpus } from "@/lib/api";

const TILE_COLORS = ["bg-sage-soft", "bg-clay-soft", "bg-navy-soft", "bg-rust-soft"];

export default function Shelf({ documents, onChanged, selectedIds, onToggle, onClear }) {
  const fileInputRef = useRef(null);
  const [loadingSample, setLoadingSample] = useState(false);
  const [uploadError, setUploadError] = useState(null);

  async function handleFileChange(e) {
    const file = e.target.files[0];
    if (!file) return;
    setUploadError(null);
    try {
      await uploadDocument(file);
      await onChanged();
    } catch (err) {
      setUploadError(err.message);
    } finally {
      e.target.value = "";
    }
  }

  async function handleRemove(id) {
    await deleteDocument(id);
    await onChanged();
  }

  async function handleLoadSample() {
    setLoadingSample(true);
    setUploadError(null);
    try {
      await loadSampleCorpus();
      await onChanged();
    } catch (err) {
      setUploadError("Couldn't load the sample corpus — is the backend running?");
    } finally {
      setLoadingSample(false);
    }
  }

  return (
    <section className="px-8 md:px-16 py-16 border-t border-line">
      <div className="flex items-end justify-between mb-10 flex-wrap gap-4">
        <div>
          <h2 className="font-display italic text-2xl text-navy">Your documents</h2>
          <p className="text-ink-soft text-sm mt-1">PDF, TXT or MD — parsed, chunked, and indexed on upload.</p>
        </div>
        {uploadError && <p className="text-rust text-xs">{uploadError}</p>}
        {documents.length > 0 && (
          <p className="text-xs text-ink-faint">
            {selectedIds.length === 0 ? (
              "Click documents to limit questions to them. None selected = search all."
            ) : (
              <>
                Searching {selectedIds.length} of {documents.length} ·{" "}
                <button onClick={onClear} className="text-navy underline underline-offset-2 hover:text-ink">
                  clear
                </button>
              </>
            )}
          </p>
        )}
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-6">
        {documents.map((doc, i) => (
          <div key={doc.id} className="group text-left">
            <div
              role="button"
              tabIndex={0}
              aria-pressed={selectedIds.includes(doc.id)}
              onClick={() => onToggle(doc.id)}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onToggle(doc.id))}
              className={`aspect-square rounded-2xl ${TILE_COLORS[i % TILE_COLORS.length]} flex items-center justify-center relative overflow-hidden cursor-pointer transition-shadow ${
                selectedIds.includes(doc.id) ? "ring-2 ring-navy" : "hover:ring-1 hover:ring-navy/30"
              }`}
            >
              <span className="font-display italic text-4xl text-ink/30">
                {doc.title.slice(0, 1).toUpperCase()}
              </span>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  handleRemove(doc.id);
                }}
                className="absolute top-2.5 right-2.5 w-6 h-6 rounded-full bg-white/80 text-ink-soft text-sm opacity-0 group-hover:opacity-100 transition-opacity hover:text-rust"
                title="Remove"
              >
                ×
              </button>
            </div>
            <p className="text-sm mt-3 text-ink truncate">{doc.title}</p>
            <p className="text-xs text-ink-faint mt-0.5">{doc.num_chunks} chunks</p>
          </div>
        ))}

        <label
          htmlFor="fileInput"
          className="aspect-square rounded-2xl border border-dashed border-line flex flex-col items-center justify-center gap-2 cursor-pointer hover:border-ink-faint transition-colors text-ink-faint"
        >
          <span className="text-2xl leading-none">+</span>
          <span className="text-xs">Add document</span>
        </label>
        <input ref={fileInputRef} id="fileInput" type="file" accept=".pdf,.txt,.md" hidden onChange={handleFileChange} />
      </div>

      {documents.length === 0 && (
        <button
          onClick={handleLoadSample}
          disabled={loadingSample}
          className="mt-8 text-sm text-navy underline underline-offset-4 hover:text-ink transition-colors disabled:opacity-50"
        >
          {loadingSample ? "Loading…" : "Or load the bundled sample corpus →"}
        </button>
      )}
    </section>
  );
}