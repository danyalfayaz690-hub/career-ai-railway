import React from "react";

interface MessageContentProps {
  content: string;
}

const BR_REGEX = /<br\s*\/?>/i;
const URL_REGEX = /^https?:\/\/[^\s<>)]+$/i;
const LINK_REGEX = /^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/i;
const UL_ITEM = /^[-*•]\s+/;
const OL_ITEM = /^\d+\.\s+/;
const HEADING = /^(#{1,3})\s+(.+)$/;
const RULE = /^(-{3,}|\*{3,}|_{3,})$/;
const QUOTE = /^>\s?/;
const FENCE = /^```/;

const linkClass =
  "font-medium text-accent-text underline decoration-accent-line underline-offset-2 transition-colors hover:decoration-current";

function splitTrailingPunctuation(url: string): { cleanUrl: string; trailing: string } {
  const match = url.match(/^(.*?)([.,;:!?]+)$/);
  if (match && match[1]) {
    return { cleanUrl: match[1], trailing: match[2] };
  }
  return { cleanUrl: url, trailing: "" };
}

function renderInlineSegment(text: string, keyPrefix: string): React.ReactNode[] {
  const tokenRegex = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*|\[[^\]]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>)]+)/g;
  const parts = text.split(tokenRegex);

  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={key} className="font-semibold">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code key={key} className="rounded-md bg-sunken px-1.5 py-0.5 font-mono text-[0.875em] text-ink">
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return (
        <em key={key} className="italic">
          {part.slice(1, -1)}
        </em>
      );
    }
    const link = part.match(LINK_REGEX);
    if (link) {
      return (
        <a key={key} href={link[2]} target="_blank" rel="noopener noreferrer" className={linkClass}>
          {link[1]}
        </a>
      );
    }
    if (URL_REGEX.test(part)) {
      const { cleanUrl, trailing } = splitTrailingPunctuation(part);
      return (
        <React.Fragment key={key}>
          <a href={cleanUrl} target="_blank" rel="noopener noreferrer" className={`${linkClass} break-all`}>
            {cleanUrl}
          </a>
          {trailing}
        </React.Fragment>
      );
    }
    return <React.Fragment key={key}>{part}</React.Fragment>;
  });
}

function renderInline(text: string): React.ReactNode[] {
  const lines = text.split(BR_REGEX);
  const nodes: React.ReactNode[] = [];
  lines.forEach((segment, lineIdx) => {
    if (lineIdx > 0) {
      nodes.push(<br key={`br-${lineIdx}`} />);
    }
    nodes.push(...renderInlineSegment(segment, `seg-${lineIdx}`));
  });
  return nodes;
}

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  return /^\|?(\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?$/.test(trimmed);
}

export const MessageContent: React.FC<MessageContentProps> = ({ content }) => {
  const rawLines = content.replace(/\r\n/g, "\n").split("\n");
  const lines: string[] = [];

  for (const rawLine of rawLines) {
    const trimmed = rawLine.trim();
    if (trimmed.startsWith("|") && trimmed.endsWith("|")) {
      lines.push(rawLine);
    } else if (BR_REGEX.test(rawLine)) {
      lines.push(...rawLine.split(BR_REGEX));
    } else {
      lines.push(rawLine);
    }
  }

  const blocks: React.ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i].trim();

    if (!line) {
      i += 1;
      continue;
    }

    // Fenced code block
    if (FENCE.test(line)) {
      const code: string[] = [];
      i += 1;
      while (i < lines.length && !FENCE.test(lines[i].trim())) {
        code.push(lines[i]);
        i += 1;
      }
      i += 1; // closing fence
      blocks.push(
        <pre
          key={`code-${i}`}
          className="scroll-quiet overflow-x-auto rounded-xl border border-line bg-sunken p-4 text-[0.8125rem] leading-6"
        >
          <code className="font-mono">{code.join("\n")}</code>
        </pre>
      );
      continue;
    }

    // Markdown tables
    if (line.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().includes("|")) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      blocks.push(
        <div key={`tbl-${i}`} className="scroll-quiet overflow-x-auto rounded-xl border border-line">
          <table className="w-full min-w-max border-collapse text-left text-sm">
            <thead className="bg-sunken text-ink">
              <tr>
                {headers.map((h, hIdx) => (
                  <th key={hIdx} className="border-b border-line px-4 py-2.5 font-semibold">
                    {renderInline(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {row.map((cell, cIdx) => (
                    <td key={cIdx} className="px-4 py-2.5 align-top leading-relaxed text-ink">
                      {renderInline(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Headings (#, ##, ###)
    const headingMatch = line.match(HEADING);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = renderInline(headingMatch[2]);
      if (level === 1) {
        blocks.push(
          <h3 key={`h-${i}`} className="mt-3 text-xl font-semibold leading-snug text-ink">
            {text}
          </h3>
        );
      } else if (level === 2) {
        blocks.push(
          <h4 key={`h-${i}`} className="mt-2.5 text-[1.0625rem] font-semibold leading-snug text-ink">
            {text}
          </h4>
        );
      } else {
        blocks.push(
          <h5 key={`h-${i}`} className="mt-2 text-base font-semibold leading-snug text-ink">
            {text}
          </h5>
        );
      }
      i += 1;
      continue;
    }

    // Horizontal rule
    if (RULE.test(line)) {
      blocks.push(<hr key={`hr-${i}`} className="my-2 border-line" />);
      i += 1;
      continue;
    }

    // Block quote
    if (QUOTE.test(line)) {
      const quoted: string[] = [];
      while (i < lines.length && QUOTE.test(lines[i].trim())) {
        quoted.push(lines[i].trim().replace(QUOTE, ""));
        i += 1;
      }
      blocks.push(
        <blockquote key={`q-${i}`} className="border-l-2 border-accent-line pl-4 text-muted">
          {renderInline(quoted.join(" "))}
        </blockquote>
      );
      continue;
    }

    // Unordered list
    if (UL_ITEM.test(line)) {
      const items: string[] = [];
      while (i < lines.length && UL_ITEM.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(UL_ITEM, ""));
        i += 1;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="list-disc space-y-1.5 pl-6 marker:text-faint">
          {items.map((item, idx) => (
            <li key={idx} className="pl-1">
              {renderInline(item)}
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // Ordered list (keeps its starting number if the model splits a list with blank lines)
    if (OL_ITEM.test(line)) {
      const start = parseInt(line, 10);
      const items: string[] = [];
      while (i < lines.length && OL_ITEM.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(OL_ITEM, ""));
        i += 1;
      }
      blocks.push(
        <ol
          key={`ol-${i}`}
          start={Number.isFinite(start) ? start : 1}
          className="list-decimal space-y-1.5 pl-6 marker:font-medium marker:text-muted"
        >
          {items.map((item, idx) => (
            <li key={idx} className="pl-1">
              {renderInline(item)}
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // Standard paragraph
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !FENCE.test(lines[i].trim()) &&
      !HEADING.test(lines[i].trim()) &&
      !RULE.test(lines[i].trim()) &&
      !QUOTE.test(lines[i].trim()) &&
      !UL_ITEM.test(lines[i].trim()) &&
      !OL_ITEM.test(lines[i].trim()) &&
      !(lines[i].includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }

    blocks.push(<p key={`p-${i}`}>{renderInline(paraLines.join(" "))}</p>);
  }

  return <div className="prose-reply flex flex-col gap-3.5">{blocks}</div>;
};
