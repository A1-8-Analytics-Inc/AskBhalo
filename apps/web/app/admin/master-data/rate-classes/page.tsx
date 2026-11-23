import { adminApiGet } from "@/lib/api";

export default async function RateClassesPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/master-data/rate-classes");
    rows = payload.data;
  } catch {
    rows = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · Master Data</p>
      <h1 className="mt-3 font-serif text-4xl">Rate classes</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Generic OEB rate classes. Detailed utility-specific classes are omitted by the publisher for confidentiality.
      </p>
      <div className="mt-8 grid gap-4">
        {rows.map((row) => (
          <article key={String(row.canonical_id)} className="rounded-lg border border-line bg-white p-6">
            <h2 className="font-serif text-2xl">{String(row.display_name)}</h2>
            <p className="mt-2 text-sm text-muted">{String(row.source_definition)}</p>
            <p className="mt-3 text-xs uppercase tracking-wide text-muted">
              {String(row.customer_segment)} · {String(row.demand_threshold || "no threshold")} ·{" "}
              {row.confidentiality_omission ? "confidentiality omission preserved" : ""}
            </p>
          </article>
        ))}
      </div>
    </div>
  );
}
