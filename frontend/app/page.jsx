"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getStatus, listDocuments } from "@/lib/api";
import Masthead from "@/components/Masthead";
import Hero from "@/components/Hero";
import Shelf from "@/components/Shelf";
import Console from "@/components/Console";
import Evidence from "@/components/Evidence";
import EvalLedger from "@/components/EvalLedger";

export default function Page() {
  const [tab, setTab] = useState("desk");
  const [status, setStatus] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [result, setResult] = useState(null);
  const [backendOnline, setBackendOnline] = useState(true);
  const consoleRef = useRef(null);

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

  return (
    <div className="max-w-6xl mx-auto min-h-screen bg-bg">
      <Masthead status={status} activeTab={tab} onTabChange={setTab} />

      {tab === "desk" ? (
        <>
          <Hero documentsCount={documents.length} onAskClick={() => consoleRef.current?.scrollIntoView({ behavior: "smooth" })} />
          <Shelf documents={documents} onChanged={refresh} />
          <Console ref={consoleRef} onResult={setResult} />
          <Evidence sources={result?.sources ?? null} />
        </>
      ) : (
        <EvalLedger />
      )}

      <footer className="px-8 md:px-16 py-8 border-t border-line text-xs text-ink-faint text-center">
        {!backendOnline
          ? "backend unreachable — is uvicorn running on the configured API_BASE?"
          : status
          ? `${status.documents_indexed} document${status.documents_indexed === 1 ? "" : "s"} indexed · ${
              status.retrieval_ready ? "index ready" : "index empty"
            }`
          : "connecting…"}
      </footer>
    </div>
  );
}
