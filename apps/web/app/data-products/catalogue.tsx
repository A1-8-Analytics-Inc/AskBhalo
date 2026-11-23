"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

export type PublicProduct = {
  id: string;
  slug?: string;
  name: string;
  status?: string;
  status_badge?: string;
  description?: string;
  value_proposition?: string;
  product_family?: string;
  lifecycle?: string;
  data_available?: boolean;
  api_available?: boolean;
  download_available?: boolean;
  history_availability?: string;
  last_updated?: string | null;
};

export type CatalogueSummary = {
  total_commercial_products: number;
  live: number;
  beta: number;
  validating: number;
  in_development: number;
  coming_soon: number;
};

const FAMILY_ORDER = [
  "Ontario Demand & Adequacy",
  "Generation & Renewables",
  "Market Prices & Congestion",
  "Operating Reserve",
  "Interties & Transmission",
  "Ontario Electricity Distributor Intelligence",
];

function badgeClass(label: string) {
  if (label === "Live" || label === "Beta") return "border-teal text-teal";
  return "border-line text-muted";
}

export default function ProductCatalogue({
  products,
  summary,
}: {
  products: PublicProduct[];
  summary?: CatalogueSummary | null;
}) {
  const [family, setFamily] = useState("all");
  const [status, setStatus] = useState("all");
  const [dataFilter, setDataFilter] = useState("all");
  const [apiFilter, setApiFilter] = useState("all");

  const statuses = useMemo(
    () => Array.from(new Set(products.map((item) => item.status_badge || item.status).filter(Boolean))) as string[],
    [products]
  );

  const filtered = products.filter((product) => {
    if (family !== "all" && product.product_family !== family) return false;
    if (status !== "all" && (product.status_badge || product.status) !== status) return false;
    if (dataFilter === "yes" && !product.data_available) return false;
    if (dataFilter === "no" && product.data_available) return false;
    if (apiFilter === "yes" && !product.api_available) return false;
    if (apiFilter === "no" && product.api_available) return false;
    return true;
  });

  const families = [
    ...FAMILY_ORDER.filter((name) => filtered.some((item) => item.product_family === name)),
    ...Array.from(new Set(filtered.map((item) => item.product_family || "Other"))).filter(
      (name) => !FAMILY_ORDER.includes(name)
    ),
  ];

  return (
    <div>
      {summary ? (
        <dl className="mt-8 grid gap-4 border-y border-line py-6 text-sm sm:grid-cols-3 lg:grid-cols-6">
          {[
            ["Total", summary.total_commercial_products],
            ["Live", summary.live],
            ["Beta", summary.beta],
            ["Validating", summary.validating],
            ["In development", summary.in_development],
            ["Coming soon", summary.coming_soon],
          ].map(([label, value]) => (
            <div key={String(label)}>
              <dt className="text-muted">{label}</dt>
              <dd className="mt-1 font-medium">{value}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      <div className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm text-muted">
          Product family
          <select
            className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-ink"
            value={family}
            onChange={(event) => setFamily(event.target.value)}
          >
            <option value="all">All families</option>
            {FAMILY_ORDER.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-muted">
          Status
          <select
            className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-ink"
            value={status}
            onChange={(event) => setStatus(event.target.value)}
          >
            <option value="all">All statuses</option>
            {statuses.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-muted">
          Data availability
          <select
            className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-ink"
            value={dataFilter}
            onChange={(event) => setDataFilter(event.target.value)}
          >
            <option value="all">All</option>
            <option value="yes">Data available</option>
            <option value="no">Data not yet available</option>
          </select>
        </label>
        <label className="text-sm text-muted">
          API availability
          <select
            className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-ink"
            value={apiFilter}
            onChange={(event) => setApiFilter(event.target.value)}
          >
            <option value="all">All</option>
            <option value="yes">API available</option>
            <option value="no">API not yet available</option>
          </select>
        </label>
      </div>

      {filtered.length === 0 ? (
        <div className="mt-10 rounded-lg border border-line bg-white p-8 text-muted">
          No products match these filters.
        </div>
      ) : (
        <div className="mt-10 space-y-12">
          {families.map((name) => (
            <section key={name}>
              <h2 className="font-serif text-2xl">{name}</h2>
              <div className="mt-5 grid gap-6 md:grid-cols-2">
                {filtered
                  .filter((product) => (product.product_family || "Other") === name)
                  .map((product) => {
                    const badge = product.status_badge || product.status || "Coming Soon";
                    return (
                      <Link
                        key={product.id}
                        href={`/data-products/${product.id}`}
                        className="rounded-lg border border-line bg-white p-8 transition hover:border-teal"
                      >
                        <div className="flex flex-wrap gap-2 text-xs uppercase tracking-wide">
                          <span className={`rounded-full border px-2 py-0.5 ${badgeClass(badge)}`}>{badge}</span>
                          <span className="rounded-full border border-line px-2 py-0.5 text-muted">
                            {product.product_family}
                          </span>
                          <span className="rounded-full border border-line px-2 py-0.5 text-muted">
                            {product.data_available ? "Data available" : "Data not yet available"}
                          </span>
                          <span className="rounded-full border border-line px-2 py-0.5 text-muted">
                            {product.api_available ? "API available" : "API not yet available"}
                          </span>
                        </div>
                        <h3 className="mt-4 font-serif text-2xl text-ink">{product.name}</h3>
                        <p className="mt-3 line-clamp-3 text-sm leading-6 text-muted">
                          {product.value_proposition || product.description}
                        </p>
                        {product.history_availability ? (
                          <p className="mt-4 text-xs text-muted">{product.history_availability}</p>
                        ) : null}
                        {product.last_updated ? (
                          <p className="mt-2 text-xs text-muted">
                            Last updated {String(product.last_updated).slice(0, 10)}
                          </p>
                        ) : null}
                      </Link>
                    );
                  })}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
