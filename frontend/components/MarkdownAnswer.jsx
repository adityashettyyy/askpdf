import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

// LLM answers arrive as markdown (tables, bold, occasionally odd full-width
// citation brackets like "【Source 2】" that some providers emit instead of
// plain "[Source 2]"). This renders that properly - actual tables, actual
// bold - instead of dumping raw markdown syntax into a <pre-wrap> div, and
// normalizes the bracket style so citations read the same regardless of
// which provider produced them.
function normalizeCitationBrackets(text) {
  return text.replace(/【/g, "[").replace(/】/g, "]");
}

const components = {
  p: ({ children }) => <p className="mb-3 leading-relaxed last:mb-0">{children}</p>,
  strong: ({ children }) => <strong className="font-semibold text-ink">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer" className="text-navy underline underline-offset-2 hover:text-ink">
      {children}
    </a>
  ),
  ul: ({ children }) => <ul className="list-disc pl-5 mb-3 space-y-1">{children}</ul>,
  ol: ({ children }) => <ol className="list-decimal pl-5 mb-3 space-y-1">{children}</ol>,
  li: ({ children }) => <li className="leading-relaxed">{children}</li>,
  h1: ({ children }) => <h4 className="font-display italic text-lg text-navy mt-5 mb-2 first:mt-0">{children}</h4>,
  h2: ({ children }) => <h4 className="font-display italic text-lg text-navy mt-5 mb-2 first:mt-0">{children}</h4>,
  h3: ({ children }) => <h4 className="font-medium text-ink mt-4 mb-1.5 first:mt-0">{children}</h4>,
  hr: () => <hr className="border-line my-4" />,
  code: ({ inline, children }) =>
    inline ? (
      <code className="font-mono text-[13px] bg-bg border border-line rounded px-1 py-0.5">{children}</code>
    ) : (
      <code className="font-mono text-[13px] block bg-bg border border-line rounded p-3 overflow-x-auto whitespace-pre">
        {children}
      </code>
    ),
  table: ({ children }) => (
    <div className="overflow-x-auto mb-3">
      <table className="w-full text-sm border-collapse">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead>{children}</thead>,
  th: ({ children }) => (
    <th className="text-left font-medium text-ink-soft border-b border-line px-3 py-2 align-bottom break-words">{children}</th>
  ),
  td: ({ children }) => <td className="border-b border-line px-3 py-2 align-top break-words">{children}</td>,
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-line pl-4 italic text-ink-soft my-3">{children}</blockquote>
  ),
};

export default function MarkdownAnswer({ text }) {
  return (
    <div className="text-[15px] text-ink">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {normalizeCitationBrackets(text)}
      </ReactMarkdown>
    </div>
  );
}