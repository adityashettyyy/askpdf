"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getStatus, listDocuments, clearWorkspace } from "@/lib/api";
import Masthead from "@/components/Masthead";
import Hero from "@/components/Hero";
import Shelf from "@/components/Shelf";
import Console from "@/components/Console";
import Evidence from "@/components/Evidence";
import EvalLedger from "@/components/EvalLedger";
import History from "@/components/History";

export default function Page() {
  const [tab, setTab] = useState("desk");
  const [status, setStatus] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [result, setResult] = useState(null);
  const [backendOnline, setBackendOnline] = useState(true);
  const [selectedIds, setSelectedIds] = useState([]);
  const consoleRef = useRef(null);

  // drop selections for documents that were deleted
  useEffect(() => {
    setSelectedIds((prev) => prev.filter((id) => documents.some((d) => d.id === id)));
  }, [documents]);

  const toggleDoc = (id) =>
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  const scopeLabel =
    documents.length === 0
      ? null
      : selectedIds.length === 0
      ? `Searching all ${documents.length} document${documents.length === 1 ? "" : "s"}`
      : `Searching ${selectedIds.length} selected document${selectedIds.length === 1 ? "" : "s"}`;

  const refresh = useCallback(async () => {
    try {
      const [s, docs] = await Promise.all([getStatus(), listDocuments()]);
      setStatus(s);
      setDocuments(docs);
      setBackendOnline(true);
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function handleClear() {
    if (!window.confirm("Delete all your documents, history and saved evaluation sets from this server?")) return;
    try {
      await clearWorkspace();
      setResult(null);
      setSelectedIds([]);
      await refresh();
    } catch {
      setBackendOnline(false);
    }
  }

  return (
    <div className="max-w-6xl mx-auto min-h-screen bg-bg">
      <Masthead status={status} activeTab={tab} onTabChange={setTab} />

      {tab === "desk" ? (
        <>
          <Hero documentsCount={documents.length} onAskClick={() => consoleRef.current?.scrollIntoView({ behavior: "smooth" })} />
          <Shelf documents={documents} onChanged={refresh} selectedIds={selectedIds} onToggle={toggleDoc} onClear={() => setSelectedIds([])} />
          <Console ref={consoleRef} onResult={setResult} docIds={selectedIds} scopeLabel={scopeLabel} />
          <Evidence sources={result?.sources ?? null} />
          <History refreshKey={result?.trace_id ?? "none"} />
        </>
      ) : (
        <EvalLedger />
      )}

      <footer className="px-8 md:px-16 py-8 border-t border-line text-xs text-ink-faint text-center space-y-2">
        {status?.private_workspace && (
          <p>
            Private to this browser — other visitors can&apos;t see your documents or questions.
            {status.workspace_ttl_days > 0 && ` Idle data is deleted after ${status.workspace_ttl_days} days.`}{" "}
            <button onClick={handleClear} className="text-navy underline underline-offset-2 hover:text-ink">
              Clear my data
            </button>
          </p>
        )}
        <p>
        {!backendOnline
          ? "backend unreachable — is uvicorn running on the configured API_BASE?"
          : status
          ? `${status.documents_indexed} document${status.documents_indexed === 1 ? "" : "s"} indexed · ${
              status.retrieval_ready ? "index ready" : "index empty"
            }`
          : "connecting…"}
        </p>
      </footer>
    </div>
  );
}