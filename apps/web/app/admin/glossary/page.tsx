import Link from "next/link";
import { adminApiGet } from "@/lib/api";

export default async function GlossaryPage() {
  let terms: Array<Record<string, unknown>> = [];
  try {
    const payload = await adminApiGet<{ data: Array<Record<string, unknown>> }>("/internal/v1/governance/glossary");
    terms = payload.data;
  } catch {
    terms = [];
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Governance · Glossary</p>
      <h1 className="mt-3 font-serif text-4xl">Business glossary</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Source definitions and Ask Bhalo canonical definitions are kept distinct. Apparent synonyms are typed, not
        collapsed.
      </p>
      <div className="mt-10 grid gap-4">
        {terms.map((term) => (
          <Link
            key={String(term.slug)}
            href={`/admin/glossary/${term.slug}`}
            className="rounded-lg border border-line bg-white p-6 hover:border-teal"
          >
            <div className="flex flex-wrap justify-between gap-3">
              <h2 className="font-serif text-2xl">{String(term.term)}</h2>
              <span className="text-xs uppercase tracking-wide text-muted">{String(term.subdomain)}</span>
            </div>
            <p className="mt-3 text-sm leading-6 text-muted">{String(term.canonical_definition)}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
