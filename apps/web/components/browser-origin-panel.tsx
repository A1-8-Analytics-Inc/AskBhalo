"use client";

import { useEffect, useState } from "react";

type OriginInfo = {
  href: string;
  origin: string;
  serviceWorker: string;
  localStorageKeys: number;
};

export function BrowserOriginPanel() {
  const [info, setInfo] = useState<OriginInfo | null>(null);
  useEffect(() => {
    const run = async () => {
      const regs = await navigator.serviceWorker?.getRegistrations?.();
      const scripts = (regs || []).map((reg) => reg.active?.scriptURL || reg.installing?.scriptURL || "registered").join(", ");
      setInfo({
        href: window.location.href,
        origin: window.location.origin,
        serviceWorker: navigator.serviceWorker?.controller?.scriptURL || scripts || "none",
        localStorageKeys: Object.keys(window.localStorage || {}).length,
      });
    };
    void run();
  }, []);
  if (!info) return null;
  return (
    <section className="mt-6 rounded-lg border border-line bg-white p-6">
      <h2 className="font-serif text-2xl">This browser origin</h2>
      <p className="mt-2 text-sm text-muted">
        Compare these values in Chrome and the IDE browser. A leftover service worker on localhost:3000 can serve a stale UI.
      </p>
      <dl className="mt-4">
        <div className="grid grid-cols-1 gap-1 border-b border-line py-3 sm:grid-cols-[220px_1fr]">
          <dt className="text-xs uppercase tracking-wide text-muted">Page URL</dt>
          <dd className="font-mono text-sm">{info.href}</dd>
        </div>
        <div className="grid grid-cols-1 gap-1 border-b border-line py-3 sm:grid-cols-[220px_1fr]">
          <dt className="text-xs uppercase tracking-wide text-muted">Origin</dt>
          <dd className="font-mono text-sm">{info.origin}</dd>
        </div>
        <div className="grid grid-cols-1 gap-1 border-b border-line py-3 sm:grid-cols-[220px_1fr]">
          <dt className="text-xs uppercase tracking-wide text-muted">Service worker</dt>
          <dd className="font-mono text-sm">{info.serviceWorker}</dd>
        </div>
        <div className="grid grid-cols-1 gap-1 py-3 sm:grid-cols-[220px_1fr]">
          <dt className="text-xs uppercase tracking-wide text-muted">localStorage keys</dt>
          <dd className="font-mono text-sm">{String(info.localStorageKeys)} (values not shown)</dd>
        </div>
      </dl>
    </section>
  );
}
