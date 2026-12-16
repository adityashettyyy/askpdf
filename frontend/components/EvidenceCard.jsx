"use client";

import { useRef, useState } from "react";

const HOVER_DELAY_MS = 500; // long enough that skimming past a card doesn't flash a popover

export default function EvidenceCard({ source }) {
  const [expanded, setExpanded] = useState(false); // click: pinned open, stays until clicked again
  const [hovering, setHovering] = useState(false); // hover: temporary preview, only while the pointer stays put
  const hoverTimer = useRef(null);

  const isTruncated = source.text.length > 200;
  const preview = isTruncated ? `${source.text.slice(0, 200)}…` : source.text;

  function handleMouseEnter() {
    if (expanded || !isTruncated) return;
    hoverTimer.current = setTimeout(() => setHovering(true), HOVER_DELAY_MS);
  }

  function handleMouseLeave() {
    clearTimeout(hoverTimer.current);
    setHovering(false);
  }

  function toggleExpanded() {
    if (!isTruncated) return;
    clearTimeout(hoverTimer.current);
    setHovering(false);
    setExpanded((prev) => !prev);
  }

  function handleKeyDown(e) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      toggleExpanded();
    }
  }

  return (
    <div
      className="relative"
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
    >
      <div
        role={isTruncated ? "button" : undefined}
        tabIndex={isTruncated ? 0 : undefined}
        aria-expanded={isTruncated ? expanded : undefined}
        onClick={toggleExpanded}
        onKeyDown={handleKeyDown}
        className={`bg-surface border border-line rounded-2xl p-5 transition-shadow ${
          isTruncated ? "cursor-pointer hover:shadow-md hover:border-navy/25" : ""
        }`}
      >
        <div className="flex items-center justify-between text-xs mb-3">
          <span className="text-navy font-medium">
            {source.doc_title} · #{source.chunk_index}
            {source.page ? ` · p. ${source.page}` : ""}
          </span>
          <span className="text-ink-faint">{source.score.toFixed(3)}</span>
        </div>

        <p className="text-sm text-ink-soft leading-relaxed whitespace-pre-wrap break-words">
          {expanded ? source.text : preview}
        </p>

        {isTruncated && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              toggleExpanded();
            }}
            className="text-xs text-navy mt-2 hover:text-ink underline underline-offset-2"
          >
            {expanded ? "Show less" : "Read full passage"}
          </button>
        )}
      </div>

      {/* Hover preview: a temporary floating panel, only shown while pointer
          lingers and the card isn't already pinned open by a click. Distinct
          from the click state on purpose - hovering is for a quick glance
          while skimming, clicking is for actually reading, and conflating
          the two (e.g. auto-pinning on hover) would make the grid jump
          around as the mouse merely passes over it. Capped at max-h-72 with
          scroll so a very long chunk can't blow out the page layout - a
          tooltip that pushes everything below it down the page stops
          feeling like a tooltip. */}
      {hovering && !expanded && (
        <div
          role="tooltip"
          className="absolute z-20 left-0 right-0 top-full mt-3 animate-rise reduce-motion-safe"
        >
          <div className="absolute -top-1.5 left-6 w-3 h-3 bg-ink rotate-45 rounded-[2px]" aria-hidden="true" />
          <div className="relative bg-ink text-white/90 text-sm leading-relaxed rounded-xl px-4 py-3.5 shadow-lg max-h-72 overflow-y-auto whitespace-pre-wrap break-words">
            {source.text}
          </div>
        </div>
      )}
    </div>
  );
}