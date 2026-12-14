import { AgentPanel } from "../components/AgentPanel";

export function ResearchPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-7 sm:px-7 lg:py-10">
      <p className="text-[11px] font-semibold tracking-[0.14em] text-brand">RESEARCH AGENT</p>
      <h1 className="mt-1 text-3xl font-semibold tracking-[-0.035em]">研究助手</h1>
      <p className="mt-2 text-sm leading-6 text-ink-muted">
        用自然语言提问。助手会规划要查的数据、逐步调用工具，并给出带来源的研究摘要；每一步都显示在下方。
      </p>
      <AgentPanel
        suggestions={[
          "巡检我的观察池，哪些股票最近有需要注意的变化？",
          "中际旭创最近的技术面和基本面怎么样？",
          "光模块板块最近有什么新闻？",
        ]}
      />
    </div>
  );
}
