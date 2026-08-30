// Talks to the FastAPI backend directly (CORS is enabled there for this
// reason) rather than through a Next.js rewrite proxy. Next.js resolves
// rewrites() destinations once at *build* time in production, so a
// rewrite-based proxy silently points at whatever backend URL existed when
// `next build` ran - a footgun for anyone deploying frontend and backend
// separately. Calling the backend directly with a build-time-injected
// NEXT_PUBLIC_ var has the same "set it before building for prod" caveat,
// but it's the standard, well-documented Next.js pattern for this rather
// than a subtle one.
const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8811";

export async function getStatus() {
  const res = await fetch(`${API_BASE}/api/status`, { cache: "no-store" });
  return res.json();
}

export async function listDocuments() {
  const res = await fetch(`${API_BASE}/api/documents`, { cache: "no-store" });
  return res.json();
}

export async function uploadDocument(file) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/documents`, { method: "POST", body: formData });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Upload failed");
  return data;
}

export async function deleteDocument(id) {
  const res = await fetch(`${API_BASE}/api/documents/${id}`, { method: "DELETE" });
  return res.json();
}

export async function loadSampleCorpus() {
  const res = await fetch(`${API_BASE}/api/documents/load-sample`, { method: "POST" });
  return res.json();
}

export async function runEval(evalSetId = "sample") {
  const res = await fetch(`${API_BASE}/api/eval/run?eval_set_id=${encodeURIComponent(evalSetId)}`, { method: "POST" });
  return res.json();
}

export async function getEvalResults(evalSetId = "sample") {
  const res = await fetch(`${API_BASE}/api/eval/results?eval_set_id=${encodeURIComponent(evalSetId)}`, { cache: "no-store" });
  return res.json();
}

export async function getEvalHistory(evalSetId = "sample") {
  const res = await fetch(`${API_BASE}/api/eval/history?eval_set_id=${encodeURIComponent(evalSetId)}`, { cache: "no-store" });
  return res.json();
}

export async function listEvalSets() {
  const res = await fetch(`${API_BASE}/api/eval/sets`, { cache: "no-store" });
  return res.json();
}

export async function generateEvalCandidates(docIds) {
  const res = await fetch(`${API_BASE}/api/eval/generate-candidates`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc_ids: docIds ?? null }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Couldn't generate questions");
  return data;
}

export async function saveCustomEvalSet(name, questions) {
  const res = await fetch(`${API_BASE}/api/eval/save-custom-set`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, questions }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Couldn't save evaluation set");
  return data;
}

export async function deleteEvalSet(evalSetId) {
  const res = await fetch(`${API_BASE}/api/eval/sets/${encodeURIComponent(evalSetId)}`, { method: "DELETE" });
  return res.json();
}

/**
 * Streams the SSE query endpoint, calling onEvent for each parsed
 * {stage, ...} payload as it arrives. Hand-rolled rather than EventSource
 * because EventSource can't send a POST body.
 */
export async function streamQuery(question, onEvent) {
  const res = await fetch(`${API_BASE}/api/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Query failed" }));
    throw new Error(err.detail || "Query failed");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundary;
    while ((boundary = buffer.indexOf("\n\n")) !== -1) {
      const rawEvent = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const dataLine = rawEvent.split("\n").find((l) => l.startsWith("data: "));
      if (!dataLine) continue;
      onEvent(JSON.parse(dataLine.slice(6)));
    }
  }
}