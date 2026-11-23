"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

type Dataset = {
  slug: string;
  name: string;
  description: string;
  category: string | null;
  subject_area?: string | null;
  regulatory_section?: string | null;
  energy_type?: string | null;
  regulated_entity_type?: string | null;
  source_status: string;
  productization_status: string;
  profiling_status?: string | null;
  available_formats: Array<{ format: string; url: string | null }>;
  report_frequency: string;
  historical_start: string | null;
  historical_start_year?: string | null;
  catalog_last_seen_at: string | null;
  products: Array<{ slug: string; name: string; role: string }>;
  metrics: Array<{ slug: string; display_name: string; role: string }>;
  ingestion_priority: number;
};

export function OebCatalog({ datasets }: { datasets: Dataset[] }) {
  const [q, setQ] = useState("");
  const [subject, setSubject] = useState("");
  const [section, setSection] = useState("");
  const [energy, setEnergy] = useState("");
  const [format, setFormat] = useState("");
  const [frequency, setFrequency] = useState("");
  const [profiling, setProfiling] = useState("");
  const [productization, setProductization] = useState("");
  const [entity, setEntity] = useState("");
  const [priority, setPriority] = useState("");

  const subjects = useMemo(
    () => Array.from(new Set(datasets.map((row) => row.subject_area || row.category || "unknown"))).sort(),
    [datasets],
  );
  const sections = useMemo(
    () => Array.from(new Set(datasets.map((row) => row.regulatory_section).filter(Boolean) as string[])).sort(),
    [datasets],
  );
  const energies = useMemo(
    () => Array.from(new Set(datasets.map((row) => row.energy_type || "unknown"))).sort(),
    [datasets],
  );
  const formats = useMemo(() => {
    const values = new Set<string>();
    datasets.forEach((row) => row.available_formats.forEach((item) => values.add(item.format)));
    return Array.from(values).sort();
  }, [datasets]);
  const frequencies = useMemo(
    () => Array.from(new Set(datasets.map((row) => row.report_frequency || "unknown"))).sort(),
    [datasets],
  );

  const filtered = datasets.filter((row) => {
    const blob = `${row.name} ${row.description}`.toLowerCase();
    if (q && !blob.includes(q.toLowerCase())) return false;
    if (subject && (row.subject_area || row.category) !== subject) return false;
    if (section && row.regulatory_section !== section) return false;
    if (energy && (row.energy_type || "unknown") !== energy) return false;
    if (format && !row.available_formats.some((item) => item.format === format)) return false;
    if (frequency && row.report_frequency !== frequency) return false;
    if (profiling && row.profiling_status !== profiling) return false;
    if (productization && row.productization_status !== productization) return false;
    if (entity && row.regulated_entity_type !== entity) return false;
    if (priority && String(row.ingestion_priority) !== priority && (priority !== "high" || row.ingestion_priority > 30))
      return false;
    return true;
  });

  return (
    <div>
      <div className="grid gap-3 rounded-lg border border-line bg-white p-4 md:grid-cols-3 lg:grid-cols-4">
        <input
          value={q}
          onChange={(event) => setQ(event.target.value)}
          placeholder="Search OEB datasets"
          className="rounded-md border border-line px-3 py-2 text-sm md:col-span-2"
        />
        <select className="rounded-md border border-line px-3 py-2 text-sm" value={subject} onChange={(e) => setSubject(e.target.value)}>
          <option value="">Subject</option>
          {subjects.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <select className="rounded-md border border-line px-3 py-2 text-sm" value={section} onChange={(e) => setSection(e.target.value)}>
          <option value="">RRR section</option>
          {sections.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <select className="rounded-md border border-line px-3 py-2 text-sm" value={energy} onChange={(e) => setEnergy(e.target.value)}>
          <option value="">Energy type</option>
          {energies.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <select className="rounded-md border border-line px-3 py-2 text-sm" value={format} onChange={(e) => setFormat(e.target.value)}>
          <option value="">File type</option>
          {formats.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <select className="rounded-md border border-line px-3 py-2 text-sm" value={frequency} onChange={(e) => setFrequency(e.target.value)}>
          <option value="">Update frequency</option>
          {frequencies.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        <select className="rounded-md border border-line px-3 py-2 text-sm" value={profiling} onChange={(e) => setProfiling(e.target.value)}>
          <option value="">Profiling status</option>
          <option value="profiled">profiled</option>
          <option value="not_profiled">not_profiled</option>
        </select>
        <select className="rounded-md border border-line px-3 py-2 text-sm" value={productization} onChange={(e) => setProductization(e.target.value)}>
          <option value="">Productization status</option>
          <option value="catalogued">catalogued</option>
          <option value="profiled">profiled</option>
          <option value="productized">productized</option>
        </select>
        <select className="rounded-md border border-line px-3 py-2 text-sm" value={entity} onChange={(e) => setEntity(e.target.value)}>
          <option value="">Entity type</option>
          <option value="electricity_distributor">electricity_distributor</option>
          <option value="natural_gas_distributor">natural_gas_distributor</option>
        </select>
        <select className="rounded-md border border-line px-3 py-2 text-sm" value={priority} onChange={(e) => setPriority(e.target.value)}>
          <option value="">Priority</option>
          <option value="high">high</option>
        </select>
      </div>
      <p className="mt-4 text-sm text-muted">
        Showing {filtered.length} of {datasets.length} catalogued datasets. Cataloguing does not ingest or productize a source.
      </p>
      <div className="mt-6 grid gap-4">
        {filtered.map((row) => (
          <Link
            key={row.slug}
            href={`/admin/sources/oeb/${row.slug}`}
            className="rounded-lg border border-line bg-white p-6 transition hover:border-teal"
          >
            <h2 className="font-serif text-2xl text-ink">{row.name}</h2>
            <p className="mt-1 text-xs uppercase tracking-wide text-muted">
              {row.subject_area || row.category || "uncategorised"} · {row.regulatory_section || "non-RRR"} ·{" "}
              {row.profiling_status || "not_profiled"}
            </p>
            <p className="mt-3 line-clamp-3 text-sm leading-6 text-muted">{row.description}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
