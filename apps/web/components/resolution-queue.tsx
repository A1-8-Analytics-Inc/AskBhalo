"use client";

import { useState } from "react";
import { apiUrl } from "@/lib/api";

type Row = Record<string, unknown>;

export function ResolutionQueue({ rows }: { rows: Row[] }) {
  const [items, setItems] = useState(rows);
  const [message, setMessage] = useState<string | null>(null);

  async function act(id: string, action: string) {
    const cookie = document.cookie.split("; ").find((part) => part.startsWith("askbhalo_admin_key="));
    const key = cookie ? decodeURIComponent(cookie.split("=")[1]) : "";
    const response = await fetch(`${apiUrl(`/internal/v1/master-data/resolution-queue/${id}/${action}`)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": key },
      body: "{}",
    });
    if (!response.ok) {
      setMessage(`Action ${action} failed (${response.status}). Ambiguous matches need an explicit organization.`);
      return;
    }
    const updated = await response.json();
    setItems((current) => current.map((row) => (row.id === id ? updated : row)));
    setMessage(`Recorded ${action} for ${String(updated.source_value)}.`);
  }

  return (
    <div>
      {message ? <p className="mb-4 text-sm text-teal">{message}</p> : null}
      <div className="overflow-x-auto rounded-lg border border-line bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              {["Source value", "Dataset", "Suggested organization", "Confidence", "Evidence", "Status", "Actions"].map((h) => (
                <th key={h} className="px-4 py-3 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((row) => (
              <tr key={String(row.id)} className="border-b border-line/70 align-top">
                <td className="px-4 py-2">{String(row.source_value)}</td>
                <td className="px-4 py-2">{String(row.source_dataset || "—")}</td>
                <td className="px-4 py-2">{String(row.suggested_organization || "—")}</td>
                <td className="px-4 py-2">{String(row.confidence)}</td>
                <td className="px-4 py-2">{String(row.evidence || "—")}</td>
                <td className="px-4 py-2">{String(row.status)}</td>
                <td className="px-4 py-2">
                  <div className="flex flex-wrap gap-2">
                    {["approve", "reject", "defer"].map((action) => (
                      <button
                        key={action}
                        className="rounded border border-line px-2 py-1 text-xs hover:border-teal"
                        onClick={() => act(String(row.id), action)}
                      >
                        {action}
                      </button>
                    ))}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
