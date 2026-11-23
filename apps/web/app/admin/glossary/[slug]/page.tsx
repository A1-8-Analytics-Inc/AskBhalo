import { adminApiGet } from "@/lib/api";

export default async function GlossaryTermPage({ params }: { params: { slug: string } }) {
  let term: Record<string, unknown> | null = null;
  try {
    term = await adminApiGet<Record<string, unknown>>(`/internal/v1/governance/glossary/${params.slug}`);
  } catch {
    term = null;
  }
  if (!term) {
    return (
      <div className="mx-auto max-w-6xl px-6 py-16">
        <h1 className="font-serif text-3xl">Term unavailable</h1>
      </div>
    );
  }
  const related = (term.related_terms as Array<Record<string, string>>) || [];
  return (
    <div className="mx-auto max-w-3xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Glossary</p>
      <h1 className="mt-3 font-serif text-4xl">{String(term.term)}</h1>
      <p className="mt-2 text-sm text-muted">Preferred term: {String(term.preferred_term)}</p>
      <section className="mt-10 space-y-6">
        <Block title="Source definition" body={String(term.source_definition || "unknown")} />
        <Block title="Ask Bhalo canonical definition" body={String(term.canonical_definition)} />
        <Block title="Business definition" body={String(term.business_definition)} />
      </section>
      <section className="mt-10">
        <h2 className="font-serif text-2xl">Related terms</h2>
        <ul className="mt-4 space-y-2 text-sm">
          {related.map((row) => (
            <li key={`${row.slug}-${row.relation_type}`}>
              <span className="uppercase tracking-wide text-muted">{row.relation_type}</span> {row.term}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function Block({ title, body }: { title: string; body: string }) {
  return (
    <article>
      <h2 className="font-serif text-2xl">{title}</h2>
      <p className="mt-3 leading-7 text-muted">{body}</p>
    </article>
  );
}
