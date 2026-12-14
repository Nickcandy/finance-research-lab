export interface AuthStatus {
  auth_required: boolean;
  authenticated: boolean;
}

export async function loadAuthStatus(): Promise<AuthStatus> {
  try {
    const response = await fetch("/api/auth/status", { cache: "no-store" });
    if (!response.ok) return { auth_required: false, authenticated: true };
    return (await response.json()) as AuthStatus;
  } catch {
    // An older server without the endpoint: behave as before (no login).
    return { auth_required: false, authenticated: true };
  }
}

export async function login(password: string): Promise<void> {
  const response = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ password }),
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as { message?: string };
    throw new Error(payload.message || "登录失败");
  }
}

export async function logout(): Promise<void> {
  await fetch("/api/auth/logout", { method: "POST" });
}
