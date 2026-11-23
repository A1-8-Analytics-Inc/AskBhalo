"use client";

import { useEffect, useRef } from "react";

declare global {
  interface Window {
    SwaggerUIBundle?: (options: Record<string, unknown>) => void;
  }
}

export function AdminApiExplorer() {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const cssId = "swagger-ui-css";
    if (!document.getElementById(cssId)) {
      const link = document.createElement("link");
      link.id = cssId;
      link.rel = "stylesheet";
      link.href = "https://unpkg.com/swagger-ui-dist@5.17.14/swagger-ui.css";
      document.head.appendChild(link);
    }
    const script = document.createElement("script");
    script.src = "https://unpkg.com/swagger-ui-dist@5.17.14/swagger-ui-bundle.js";
    script.onload = () => {
      if (!host.current || !window.SwaggerUIBundle) return;
      window.SwaggerUIBundle({
        url: "/admin/docs/openapi",
        dom_id: "#askbhalo-admin-swagger",
        persistAuthorization: true,
        defaultModelsExpandDepth: -1,
        docExpansion: "list",
        requestInterceptor: (request: { url: string }) => {
          try {
            const parsed = new URL(request.url, window.location.origin);
            if (parsed.pathname.startsWith("/internal/v1/")) {
              parsed.pathname = `/admin-api/${parsed.pathname.slice("/internal/v1/".length)}`;
              request.url = parsed.toString();
            }
          } catch {
            /* keep original url */
          }
          return request;
        },
      });
    };
    document.body.appendChild(script);
    return () => {
      script.remove();
    };
  }, []);

  return (
    <div className="mx-auto max-w-6xl px-6 py-10">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · API Explorer</p>
      <h1 className="mt-3 font-serif text-4xl">Ask Bhalo Admin API</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Internal platform operations, governance and data-product management APIs.
      </p>
      <p className="mt-4 inline-block bg-[#b42318] px-3 py-1 text-xs uppercase tracking-wide text-paper">
        Internal Ask Bhalo interface. Not part of the commercial customer API contract.
      </p>
      <div id="askbhalo-admin-swagger" ref={host} className="mt-8 bg-white" />
    </div>
  );
}
