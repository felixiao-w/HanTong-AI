import React from "react";

interface MarkdownMessageProps {
  content: string;
}

function renderInline(text: string): React.ReactNode[] {
  const tokens: React.ReactNode[] = [];
  const pattern = /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let keyIdx = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      tokens.push(text.slice(lastIndex, match.index));
    }

    const token = match[0];
    if (token.startsWith("`") && token.endsWith("`")) {
      tokens.push(
        <code
          key={`c-${keyIdx++}`}
          className="rounded border border-stone-200 bg-stone-100 px-1.5 py-0.5 font-mono text-[12.5px] text-red-900"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (
      (token.startsWith("**") && token.endsWith("**")) ||
      (token.startsWith("__") && token.endsWith("__"))
    ) {
      tokens.push(
        <strong key={`b-${keyIdx++}`} className="font-semibold text-zinc-900">
          {renderInline(token.slice(2, -2))}
        </strong>
      );
    } else if (
      (token.startsWith("*") && token.endsWith("*")) ||
      (token.startsWith("_") && token.endsWith("_"))
    ) {
      tokens.push(
        <em key={`i-${keyIdx++}`} className="italic text-zinc-800">
          {renderInline(token.slice(1, -1))}
        </em>
      );
    }

    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    tokens.push(text.slice(lastIndex));
  }

  return tokens;
}

export function MarkdownMessage({ content }: MarkdownMessageProps) {
  const lines = (content || "").replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith("```")) {
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length && lines[i].trim().startsWith("```")) {
        i += 1;
      }
      blocks.push(
        <pre
          key={`pre-${blockKey++}`}
          className="my-2 overflow-x-auto rounded-xl border border-stone-200 bg-stone-900 px-3.5 py-2.5 font-mono text-xs leading-relaxed text-stone-100"
        >
          <code>{codeLines.join("\n")}</code>
        </pre>
      );
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      blocks.push(
        <hr key={`hr-${blockKey++}`} className="my-3 border-stone-200" />
      );
      i += 1;
      continue;
    }

    // Headings (#, ##, ###, ####)
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = headingMatch[2];
      const headingClass =
        level === 1
          ? "mt-3 mb-1.5 text-base font-bold text-zinc-900"
          : level === 2
          ? "mt-3 mb-1.5 text-[15px] font-bold text-zinc-900"
          : level === 3
          ? "mt-2.5 mb-1 text-sm font-semibold text-zinc-900 border-b border-stone-100 pb-1"
          : "mt-2 mb-1 text-[13.5px] font-semibold text-red-800";

      blocks.push(
        <div key={`h-${blockKey++}`} className={headingClass}>
          {renderInline(text)}
        </div>
      );
      i += 1;
      continue;
    }

    // Blockquote
    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i += 1;
      }
      blocks.push(
        <blockquote
          key={`bq-${blockKey++}`}
          className="my-2 rounded-r-lg border-l-[3px] border-red-700/70 bg-stone-50 px-3 py-2 text-[13.5px] leading-relaxed text-stone-700"
        >
          {quoteLines.map((qLine, qIdx) => (
            <p key={qIdx} className={qIdx > 0 ? "mt-1" : undefined}>
              {renderInline(qLine)}
            </p>
          ))}
        </blockquote>
      );
      continue;
    }

    // Unordered list
    if (/^[-*+]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*+]\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ul
          key={`ul-${blockKey++}`}
          className="my-1.5 list-disc space-y-1 pl-5 text-sm leading-relaxed text-zinc-800"
        >
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item)}</li>
          ))}
        </ul>
      );
      continue;
    }

    // Ordered list
    if (/^\d+[.)]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ol
          key={`ol-${blockKey++}`}
          className="my-1.5 list-decimal space-y-1.5 pl-5 text-sm leading-relaxed text-zinc-800"
        >
          {items.map((item, idx) => (
            <li key={idx} className="pl-0.5">
              {renderInline(item)}
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // Paragraph (collect consecutive non-special lines)
    const paraLines: string[] = [];
    while (i < lines.length) {
      const curr = lines[i].trim();
      if (
        !curr ||
        curr.startsWith("```") ||
        curr.startsWith(">") ||
        /^(#{1,4})\s+/.test(curr) ||
        /^(-{3,}|\*{3,}|_{3,})$/.test(curr) ||
        /^[-*+]\s+/.test(curr) ||
        /^\d+[.)]\s+/.test(curr)
      ) {
        break;
      }
      paraLines.push(lines[i].trim());
      i += 1;
    }

    blocks.push(
      <p key={`p-${blockKey++}`} className="my-1.5 text-sm leading-[1.7] text-zinc-800">
        {paraLines.map((pLine, pIdx) => (
          <React.Fragment key={pIdx}>
            {pIdx > 0 && <br />}
            {renderInline(pLine)}
          </React.Fragment>
        ))}
      </p>
    );
  }

  return <div className="space-y-1 break-words">{blocks}</div>;
}
