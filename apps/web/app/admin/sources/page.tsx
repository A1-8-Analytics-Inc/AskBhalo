import Link from "next/link";
import { adminApiGet } from "@/lib/api";

export default async function SourcesPage() {
  let publishers: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/sources");
    publishers = payload.data;
  } catch {
    publishers = [];
  }

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Sources</p>
      <h1 className="mt-3 font-serif text-4xl">Authoritative publishers</h1>
      <p className="mt-3 max-w-2xl text-muted">
        A source catalog records what a publisher emits. Cataloguing is not ingestion. IESO and OEB are registered;
        CER, NRCan and Statistics Canada remain future publishers.
      </p>
      <div className="mt-10 grid gap-6 md:grid-cols-2">
        {publishers.length === 0 ? (
          <div className="rounded-lg border border-line bg-white p-8 text-muted">
            Start the API and run <code>python -m data_platform.cli catalog ieso</code>.
          </div>
        ) : (
          publishers.map((row) => (
            <Link
              key={String(row.slug)}
              href={String(row.href || `/admin/sources/${row.slug}`)}
              className="rounded-lg border border-line bg-white p-8 hover:border-teal"
            >
              <p className="text-xs uppercase tracking-wide text-muted">{String(row.jurisdiction)}</p>
              <h2 className="mt-2 font-serif text-2xl">{String(row.name)}</h2>
              <p className="mt-3 text-sm text-muted">{String(row.domain)}</p>
              <p className="mt-6 text-sm">
                {String(row.dataset_count)} datasets catalogued
              </p>
            </Link>
          ))
        )}
        {["CER", "NRCan", "Statistics Canada", "Ontario Ministry of Energy"].map((name) => (
          <div key={name} className="rounded-lg border border-dashed border-line p-8 text-muted">
            <p className="text-xs uppercase tracking-wide">Future publisher</p>
            <h2 className="mt-2 font-serif text-2xl text-ink/40">{name}</h2>
            <p className="mt-3 text-sm">Not implemented. Distinct from OEB, IESO and licensed distributors.</p>
          </div>
        ))}
      </div>
    </div>
  );
}
