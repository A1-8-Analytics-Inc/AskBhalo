import Link from "next/link";
import { apiGet } from "@/lib/api";

type PublicProduct = {
  id: string;
  name: string;
  status?: string;
  description?: string;
};

export default async function HomePage() {
  let product: PublicProduct | null = null;
  try {
    const payload = await apiGet<{ data: PublicProduct[] }>("/api/v1/products");
    product =
      payload.data.find((item) => item.id === "energy.ontario.electricity_demand") ?? payload.data[0] ?? null;
  } catch {
    product = null;
  }

  return (
    <div className="mx-auto max-w-6xl px-6 py-16">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Canadian public data, productized</p>
      <h1 className="mt-4 max-w-3xl font-serif text-5xl leading-tight text-ink">
        Clean, governed, historically versioned data products from authoritative public sources.
      </h1>
      <p className="mt-6 max-w-2xl text-lg leading-8 text-muted">
        Ask Bhalo acquires public Canadian data, preserves the original source, and publishes a
        canonical contract that analysts, data scientists, and applications can trust.
      </p>
      <div className="mt-10 flex gap-4">
        <Link
          href="/data-products"
          className="rounded-md bg-teal px-5 py-2.5 text-sm font-medium text-paper hover:bg-teal-soft"
        >
          Browse data products
        </Link>
        <Link href="/developers" className="rounded-md border border-line px-5 py-2.5 text-sm text-ink">
          API documentation
        </Link>
      </div>

      <section className="mt-20 grid gap-10 border-t border-line pt-12 md:grid-cols-3">
        {[
          ["Authoritative", "Federal, Ontario, and selected municipal sources — starting with IESO."],
          ["Governed", "Immutable raw snapshots, quality rules, lineage, and a versioned data contract."],
          ["Reusable", "One product feeds analysts, models, APIs, and internal applications."],
        ].map(([title, body]) => (
          <div key={title}>
            <h2 className="font-serif text-2xl text-ink">{title}</h2>
            <p className="mt-3 text-sm leading-6 text-muted">{body}</p>
          </div>
        ))}
      </section>

      {product ? (
        <section className="mt-16 rounded-lg border border-line bg-white p-8">
          <p className="text-xs uppercase tracking-[0.18em] text-muted">Released product</p>
          <h2 className="mt-2 font-serif text-3xl">{product.name}</h2>
          <p className="mt-3 max-w-2xl text-muted">{product.description}</p>
          <Link
            href={`/data-products/${product.id}`}
            className="mt-6 inline-block text-sm font-medium text-teal hover:underline"
          >
            Open product →
          </Link>
        </section>
      ) : null}
    </div>
  );
}
