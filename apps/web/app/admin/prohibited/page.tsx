import { adminApiGet } from "@/lib/api";

export default async function ProhibitedPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/portfolio/prohibited-calculations");
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Prohibited calculations</p>
      <h1 className="mt-3 font-serif text-4xl">Prohibited calculations</h1>
      <div className="mt-8 grid gap-4">
        {rows.map((row) => (
          <div key={String(row.key)} className="rounded-lg border border-line bg-white p-6">
            <h2 className="font-serif text-2xl">{String(row.name)}</h2>
            <p className="mt-2 text-sm text-muted">{String(row.description)}</p>
            <p className="mt-2 text-xs uppercase tracking-wide text-muted">Forbidden claim: {String(row.forbidden_claim)}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
