import type { ReactNode } from "react";

/**
 * Renders the small Markdown subset the agent writes (headings, lists, bold, links, paragraphs)
 * as React elements. No HTML is ever injected, so model output cannot run script.
 */
export function MiniMarkdown({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  let paragraph: string[] = [];

  const flushParagraph = () => {
    if (paragraph.length) blocks.push(<p key={blocks.length} className="mt-2 leading-7">{inline(paragraph.join(" "))}</p>);
    paragraph = [];
  };
  const flushList = () => {
    if (!list) return;
    const items = list.items.map((item, index) => <li key={index} className="leading-7">{inline(item)}</li>);
    blocks.push(list.ordered
      ? <ol key={blocks.length} className="mt-2 list-decimal space-y-0.5 pl-5">{items}</ol>
      : <ul key={blocks.length} className="mt-2 list-disc space-y-0.5 pl-5">{items}</ul>);
    list = null;
  };

  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
    const numbered = line.match(/^\s*\d+[.)、]\s+(.*)$/);
    if (heading) {
      flushParagraph();
      flushList();
      const level = heading[1]!.length;
      blocks.push(level <= 2
        ? <h3 key={blocks.length} className="mt-5 border-b border-line pb-1 text-[15px] font-semibold first:mt-0">{inline(heading[2]!)}</h3>
        : <h4 key={blocks.length} className="mt-4 text-sm font-semibold">{inline(heading[2]!)}</h4>);
    } else if (bullet || numbered) {
      flushParagraph();
      const ordered = Boolean(numbered);
      if (!list || list.ordered !== ordered) {
        flushList();
        list = { ordered, items: [] };
      }
      list.items.push((bullet ?? numbered)![1]!);
    } else if (!line.trim() || /^-{3,}$/.test(line.trim())) {
      flushParagraph();
      flushList();
    } else {
      flushList();
      paragraph.push(line.trim());
    }
  }
  flushParagraph();
  flushList();
  return <div className="text-sm text-ink">{blocks}</div>;
}

function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  const pattern = /\*\*(.+?)\*\*|\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|`([^`]+)`/g;
  let last = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text))) {
    if (match.index > last) out.push(text.slice(last, match.index));
    if (match[1]) out.push(<strong key={match.index} className="font-semibold">{match[1]}</strong>);
    else if (match[2]) out.push(<a key={match.index} href={match[3]} target="_blank" rel="noreferrer" className="text-brand underline">{match[2]}</a>);
    else if (match[4]) out.push(<code key={match.index} className="rounded bg-surface-muted px-1 text-[12px]">{match[4]}</code>);
    last = match.index + match[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
