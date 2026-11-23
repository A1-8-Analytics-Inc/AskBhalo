"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

type Dataset = {
  slug: string;
  name: string;
  description: string;
  category: string | null;
  source_status: string;
  productization_status: string;
  available_formats: Array<{ format: string; url: string | null }>;
  report_frequency: string;
  historical_start: string | null;
  historical_end: string | null;
  catalog_last_seen_at: string | null;
  products: Array<{ slug: string; name: string; role: string }>;
  metrics: Array<{ slug: string; display_name: string; role: string }>;
  ingestion_priority: number;
};

const STATUSES = ["", "current", "archived", "historical", "removed_from_directory"];
const PRODUCTIZATION = [
  "",
  "discovered",
  "catalogued",
  "profiled",
  "ingestion_ready",
  "ingesting",
  "raw_available",
  "standardized",
  "governed",
  "productized",
  "deprecated",
  "archived",
  "failed",
];

export function IesoCatalog({
  datasets,
  categories,
}: {
  datasets: Dataset[];
  categories: string[];
}) {
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [format, setFormat] = useState("");
  const [frequency, setFrequency] = useState("");
  const [historical, setHistorical] = useState("");
  const [productization, setProductization] = useState("");
  const [product, setProduct] = useState("");
  const [metric, setMetric] = useState("");

  const formats = useMemo(() => {
    const values = new Set<string>();
    datasets.forEach((row) => {
      row.available_formats.forEach((item) => values.add(item.format));
      if (row.available_formats.length === 0) values.add("unknown");
    });
    return Array.from(values).sort();
  }, [datasets]);

  const frequencies = useMemo(() => {
    return Array.from(new Set(datasets.map((row) => row.report_frequency || "unknown"))).sort();
  }, [datasets]);

  const filtered = datasets.filter((row) => {
    const blob = `${row.name} ${row.description} ${row.products.map((p) => p.name).join(" ")} ${row.metrics
      .map((m) => m.display_name)
      .join(" ")}`.toLowerCase();
    if (q && !blob.includes(q.toLowerCase())) return false;
    if (category && row.category !== category) return false;
    if (status && row.source_status !== status) return false;
    if (format) {
      const names = row.available_formats.map((item) => item.format);
      if (format === "unknown" && names.length) return false;
      if (format !== "unknown" && !names.includes(format)) return false;
    }
    if (frequency && (row.report_frequency || "unknown") !== frequency) return false;
    if (historical === "yes" && !row.historical_start) return false;
    if (historical === "no" && row.historical_start) return false;
    if (historical === "unknown" && row.historical_start) return false;
    if (productization && row.productization_status !== productization) return false;
    if (product && !row.products.some((item) => item.slug === product || item.name === product)) return false;
    if (metric && !row.metrics.some((item) => item.slug === metric || item.display_name.toLowerCase().includes(metric.toLowerCase())))
      return false;
    return true;
  });

  return (
    <div>
      <div className="grid gap-3 rounded-lg border border-line bg-white p-4 md:grid-cols-3 lg:grid-cols-4">
        <input
          value={q}
          onChange={(event) => setQ(event.target.value)}
          placeholder="Search name, description, glossary, metric, product"
          className="rounded-md border border-line px-3 py-2 text-sm md:col-span-2"
        />
        <Select label="Category" value={category} onChange={setCategory} options={["", ...categories]} />
        <Select label="Current / Archived" value={status} onChange={setStatus} options={STATUSES} />
        <Select label="Format" value={format} onChange={setFormat} options={["", ...formats]} />
        <Select label="Frequency" value={frequency} onChange={setFrequency} options={["", ...frequencies]} />
        <Select label="Historical coverage" value={historical} onChange={setHistorical} options={["", "yes", "no", "unknown"]} />
        <Select label="Productization" value={productization} onChange={setProductization} options={PRODUCTIZATION} />
        <input
          value={product}
          onChange={(event) => setProduct(event.target.value)}
          placeholder="Data product"
          className="rounded-md border border-line px-3 py-2 text-sm"
        />
        <input
          value={metric}
          onChange={(event) => setMetric(event.target.value)}
          placeholder="Metric"
          className="rounded-md border border-line px-3 py-2 text-sm"
        />
      </div>
      <p className="mt-4 text-sm text-muted">
        Showing {filtered.length} of {datasets.length} catalogued datasets. Cataloguing does not ingest a source.
      </p>
      <div className="mt-6 grid gap-4">
        {filtered.map((row) => (
          <Link
            key={row.slug}
            href={`/admin/sources/ieso/${row.slug}`}
            className="rounded-lg border border-line bg-white p-6 transition hover:border-teal"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="font-serif text-2xl text-ink">{row.name}</h2>
                <p className="mt-1 text-xs uppercase tracking-wide text-muted">
                  {row.category || "Uncategorised"} · {row.source_status}
                </p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs">
                <Badge>{row.productization_status.replaceAll("_", " ")}</Badge>
                {(row.available_formats.length ? row.available_formats : [{ format: "unknown", url: null }]).map((item) => (
                  <Badge key={item.format}>{item.format}</Badge>
                ))}
              </div>
            </div>
            <p className="mt-3 line-clamp-3 text-sm leading-6 text-muted">{row.description}</p>
            <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
              <Item label="Frequency" value={row.report_frequency || "unknown"} />
              <Item
                label="Historical coverage"
                value={
                  row.historical_start
                    ? `${row.historical_start} → ${row.historical_end || "present"}`
                    : "unknown"
                }
              />
              <Item
                label="Products"
                value={row.products.length ? row.products.map((item) => item.name).join(", ") : "none"}
              />
              <Item
                label="Metrics"
                value={row.metrics.length ? row.metrics.map((item) => item.display_name).join(", ") : "none"}
              />
            </dl>
            <p className="mt-3 text-xs text-muted">
              Last catalog check{" "}
              {row.catalog_last_seen_at ? String(row.catalog_last_seen_at).slice(0, 19).replace("T", " ") : "—"}
            </p>
          </Link>
        ))}
      </div>
    </div>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: string[];
}) {
  return (
    <label className="text-xs text-muted">
      {label}
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="mt-1 w-full rounded-md border border-line px-3 py-2 text-sm text-ink"
      >
        {options.map((option) => (
          <option key={option || "all"} value={option}>
            {option || "All"}
          </option>
        ))}
      </select>
    </label>
  );
}

function Badge({ children }: { children: React.ReactNode }) {
  return <span className="rounded-full border border-line px-2 py-0.5 uppercase tracking-wide text-muted">{children}</span>;
}

function Item({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-muted">{label}</dt>
      <dd className="mt-1 text-ink">{value}</dd>
    </div>
  );
}
