"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

export function AccountForm() {
  const params = useSearchParams();
  const next = params.get("next") || "/account";
  const [apiKey, setApiKey] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [history, setHistory] = useState<number | null>(null);

  async function signIn(event: React.FormEvent) {
    event.preventDefault();
    setMessage(null);
    const response = await fetch("/account/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ apiKey }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      setMessage(payload.error || "Sign-in failed.");
      return;
    }
    if (payload.role === "admin") {
      window.location.href = next.startsWith("/admin") ? next : "/admin";
      return;
    }
    setHistory(payload.history_limit_years ?? null);
    setMessage("Signed in. Historical access is determined by your account.");
  }

  async function signOut() {
    await fetch("/account/session", { method: "DELETE" });
    window.location.href = "/account";
  }

  return (
    <div className="mx-auto max-w-xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Account</p>
      <h1 className="mt-3 font-serif text-4xl">Account</h1>
      <p className="mt-4 leading-7 text-muted">
        Identify with your Ask Bhalo API key. Administrators are taken to the operator console.
        Customer keys do not unlock Admin.
      </p>
      {process.env.NODE_ENV !== "production" ? (
        <p className="mt-4 rounded-md border border-line bg-white p-4 text-sm text-muted">
          Local development: use the administrator key from <code>.env</code> (
          <code>DEV_API_KEY_ADMIN</code>). Chrome and the IDE browser must both open{" "}
          <strong>http://localhost:3000</strong> — not <code>127.0.0.1</code> and not the API on
          port 8000. When <code>ASK_BHALO_DEV_ROLE=ADMIN</code> is set for the Next.js process,
          both browsers share that DEV-ONLY Admin identity.
        </p>
      ) : null}
      <form onSubmit={signIn} className="mt-10 space-y-4">
        <label className="block text-sm">
          API key
          <input
            value={apiKey}
            onChange={(event) => setApiKey(event.target.value)}
            className="mt-1 w-full rounded-md border border-line px-3 py-2"
            autoComplete="off"
          />
        </label>
        <div className="flex gap-3">
          <button type="submit" className="rounded-md bg-teal px-4 py-2 text-sm text-paper">
            Sign in
          </button>
          <button type="button" onClick={signOut} className="rounded-md border border-line px-4 py-2 text-sm">
            Sign out
          </button>
        </div>
      </form>
      {history != null ? (
        <p className="mt-8 rounded-lg border border-line bg-white p-5 text-sm">
          Historical access available to your account: <strong>{history} year{history === 1 ? "" : "s"}</strong>
        </p>
      ) : null}
      {message ? <p className="mt-6 text-sm text-muted">{message}</p> : null}
    </div>
  );
}
