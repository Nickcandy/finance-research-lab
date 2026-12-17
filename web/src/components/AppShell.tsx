import type { ReactNode } from "react";
import { Sidebar } from "./Sidebar";

interface AppShellProps {
  children: ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  return (
    <div className="min-h-screen bg-canvas text-ink lg:flex">
      <Sidebar />
      <div className="border-b border-white/10 bg-sidebar px-4 py-3 text-white lg:hidden">
        <div className="mx-auto flex max-w-6xl items-center gap-3">
          <div className="grid size-9 place-items-center rounded-lg bg-brand text-sm font-bold">F</div>
          <div>
            <p className="text-sm font-semibold">Finance Lab</p>
            <p className="text-[11px] text-sidebar-muted">A 股研究工作台</p>
          </div>
          <nav className="ml-auto flex gap-3 text-xs font-semibold" aria-label="移动端导航">
            <a href="/today" className="text-sidebar-muted hover:text-white">今日</a>
            <a href="/events" className="text-sidebar-muted hover:text-white">全部事件</a>
            <a href="/research" className="text-sidebar-muted hover:text-white">助手</a>
            <a href="/watchlist" className="text-sidebar-muted hover:text-white">观察池</a>
            <a href="/history" className="text-sidebar-muted hover:text-white">记录</a>
            <a href="/quant" className="text-sidebar-muted hover:text-white">量化</a>
            <a href="/value" className="text-sidebar-muted hover:text-white">价值</a>
          </nav>
        </div>
      </div>
      <main className="min-w-0 flex-1">{children}</main>
    </div>
  );
}
