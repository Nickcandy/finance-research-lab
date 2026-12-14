import { useMutation } from "@tanstack/react-query";
import { LockKeyhole } from "lucide-react";
import { useState } from "react";
import { login } from "../data/auth";

export function LoginPage({ onSuccess }: { onSuccess: () => void }) {
  const [password, setPassword] = useState("");
  const mutation = useMutation({ mutationFn: () => login(password), onSuccess });
  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-5">
      <form
        className="w-full max-w-sm rounded-2xl border border-line bg-surface p-8 shadow-panel"
        onSubmit={(event) => { event.preventDefault(); mutation.mutate(); }}
      >
        <div className="mx-auto grid size-12 place-items-center rounded-full bg-brand-soft text-brand"><LockKeyhole className="size-5" /></div>
        <h1 className="mt-5 text-center text-xl font-semibold">Finance Lab</h1>
        <p className="mt-1 text-center text-sm text-ink-muted">请输入访问密码</p>
        <label className="mt-6 block">
          <span className="sr-only">访问密码</span>
          <input
            type="password"
            autoFocus
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="w-full rounded-lg border border-line bg-canvas px-3 py-2.5 text-sm outline-none focus:border-brand"
            placeholder="访问密码"
          />
        </label>
        {mutation.isError && <p className="mt-3 text-xs text-risk">{mutation.error.message}</p>}
        <button type="submit" disabled={!password || mutation.isPending} className="mt-5 h-10 w-full rounded-lg bg-brand text-sm font-semibold text-white disabled:opacity-60">
          {mutation.isPending ? "登录中…" : "登录"}
        </button>
      </form>
    </div>
  );
}
