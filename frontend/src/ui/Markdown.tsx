import type { ReactNode } from "react";

/**
 * Renders the small part of Markdown that Badi's answers use: paragraphs, headings, lists,
 * bold and code. It builds React elements and never HTML, so text from field notes or the
 * model can't inject markup.
 */
export function Markdown({ text }: { text: string }) {
  return <div className="markdown">{parseBlocks(text)}</div>;
}

const BULLET = /^\s*[-*]\s+/;
const NUMBER = /^\s*\d+[.)]\s+/;
const HEADING = /^#{1,6}\s+/;

function parseBlocks(text: string): ReactNode[] {
  const lines = text.split("\n");
  const blocks: ReactNode[] = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index] ?? "";
    const key = index;
    const marker = [BULLET, NUMBER].find((pattern) => pattern.test(line));
    if (marker) {
      const items: ReactNode[] = [];
      while (marker.test(lines[index] ?? "")) {
        items.push(<li key={index}>{parseInline((lines[index] ?? "").replace(marker, ""))}</li>);
        index += 1;
      }
      blocks.push(marker === BULLET ? <ul key={key}>{items}</ul> : <ol key={key}>{items}</ol>);
      continue;
    }
    if (HEADING.test(line)) {
      blocks.push(<h4 key={key}>{parseInline(line.replace(HEADING, ""))}</h4>);
    } else if (line.trim()) {
      blocks.push(<p key={key}>{parseInline(line)}</p>);
    }
    index += 1;
  }
  return blocks;
}

function parseInline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((part, index) => {
    const key = `${index}-${part}`;
    if (part.startsWith("**") && part.length > 4) return <strong key={key}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("`") && part.length > 2) return <code key={key}>{part.slice(1, -1)}</code>;
    return part;
  });
}
