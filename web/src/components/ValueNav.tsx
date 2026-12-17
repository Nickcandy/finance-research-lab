const TABS = [
  { href: "/value", label: "学习总览", match: (p: string) => p === "/value" || p.startsWith("/value/lessons") },
  { href: "/value/letters", label: "股东信", match: (p: string) => p === "/value/letters" },
  { href: "/value/calculator", label: "估值计算器", match: (p: string) => p === "/value/calculator" },
  { href: "/value/glossary", label: "术语表", match: (p: string) => p === "/value/glossary" },
];

/** Header and tab row shared by the value-investing pages. */
export function ValueHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  const path = window.location.pathname;
  return (
    <>
      <p className="text-[11px] font-semibold tracking-[0.14em] text-brand">VALUE INVESTING</p>
      <h1 className="mt-1 text-3xl font-semibold tracking-[-0.035em]">{title}</h1>
      {subtitle && <p className="mt-2 max-w-3xl text-sm leading-6 text-ink-muted">{subtitle}</p>}
      <nav className="mt-5 flex flex-wrap gap-1 border-b border-line" aria-label="价值投资">
        {TABS.map((tab) => {
          const active = tab.match(path);
          return (
            <a key={tab.href} href={tab.href} aria-current={active ? "page" : undefined}
              className={`-mb-px border-b-2 px-3 py-2 text-sm font-semibold ${active ? "border-brand text-brand" : "border-transparent text-ink-muted hover:text-ink"}`}>
              {tab.label}
            </a>
          );
        })}
      </nav>
    </>
  );
}
