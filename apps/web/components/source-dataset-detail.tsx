"use client";

import { useState } from "react";
import Link from "next/link";
import { RelationshipGraph } from "@/components/relationship-graph";

const TABS = [
  "Overview",
  "Files",
  "Archives",
  "Fields",
  "Dictionary",
  "Glossary",
  "Metrics",
  "Entities",
  "Relationships",
  "Quality",
  "Potential Products",
  "Source",
] as const;

type Dataset = Record<string, unknown> & {
  name: string;
  slug: string;
  description: string;
  fields?: Array<Record<string, unknown>>;
  glossary?: Array<Record<string, unknown>>;
  metrics?: Array<Record<string, string>>;
  products?: Array<Record<string, string>>;
  relationships?: Array<Record<string, string>>;
  quality?: Record<string, unknown>;
  lineage?: Record<string, unknown>;
};

export function SourceDatasetDetail({ dataset }: { dataset: Dataset }) {
  const [tab, setTab] = useState<(typeof TABS)[number]>("Overview");
  const fields = dataset.fields || [];
  const glossary = dataset.glossary || [];
  const metrics = dataset.metrics || [];
  const products = dataset.products || [];
  const relationships = dataset.relationships || [];
  const nodes = Array.from(
    new Map(
      relationships.flatMap((edge) => [
        [edge.source_entity_id, { type: edge.source_entity_type, id: edge.source_entity_id, label: edge.source_entity_id }],
        [edge.target_entity_id, { type: edge.target_entity_type, id: edge.target_entity_id, label: edge.target_entity_id }],
      ])
    ).values()
  );

  return (
    <div className="mx-auto max-w-6xl px-6 py-12">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Sources · IESO</p>
      <h1 className="mt-3 font-serif text-4xl">{dataset.name}</h1>
      <p className="mt-4 max-w-3xl leading-7 text-muted">{dataset.description}</p>
      <dl className="mt-8 grid gap-4 border-y border-line py-6 text-sm sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Category", String(dataset.category || "unknown")],
          ["Lifecycle", String(dataset.source_status)],
          ["Source health", String(dataset.source_health || "unknown")],
          ["Last seen", dataset.last_seen_at ? String(dataset.last_seen_at).slice(0, 16).replace("T", " ") : "—"],
          ["Productization", String(dataset.productization_status).replaceAll("_", " ")],
          ["Frequency", String(dataset.report_frequency || dataset.publication_frequency || "unknown")],
          ["Publisher retention", String(dataset.published_retention_days ? `${dataset.published_retention_days} days` : dataset.source_retention_type || "unknown")],
          ["Bhalo first captured", dataset.bhalo_retained_history && typeof dataset.bhalo_retained_history === "object" && (dataset.bhalo_retained_history as { first_captured_at?: string }).first_captured_at ? String((dataset.bhalo_retained_history as { first_captured_at?: string }).first_captured_at).slice(0, 16) : "—"],
          ["Capture priority", String(dataset.capture_priority || "—")],
          ["Loss risk", String(dataset.historical_loss_risk || "unknown")],
        ].map(([k, v]) => (
          <div key={k}>
            <dt className="text-muted">{k}</dt>
            <dd className="mt-1 capitalize text-ink">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-8 flex gap-6 overflow-x-auto border-b border-line">
        {TABS.map((item) => (
          <button
            key={item}
            onClick={() => setTab(item)}
            className={`-mb-px pb-3 text-sm ${tab === item ? "border-b-2 border-teal text-ink" : "text-muted"}`}
          >
            {item}
          </button>
        ))}
      </div>
      <div className="py-8">
        {tab === "Overview" && (
          <div className="max-w-3xl space-y-4 leading-7 text-muted">
            <p>{dataset.description}</p>
            <p>
              This record is a <strong className="text-ink">source dataset</strong> — what the publisher emits. It may
              exist in the catalog without an Ask Bhalo ingestion pipeline or commercial product.
            </p>
            <p>
              Grain: {String(dataset.data_grain || "unknown")}. Geographic coverage:{" "}
              {String(dataset.geographic_coverage || "unknown")}.
            </p>
            {Array.isArray(dataset.versions) && dataset.versions.length > 0 ? (
              <div>
                <h3 className="font-serif text-xl text-ink">Captured report versions</h3>
                <p className="mt-2 text-sm">
                  Publisher retention is the public rolling window. Ask Bhalo retained history is every
                  artifact captured before it disappeared from that window.
                </p>
                <ul className="mt-3 space-y-1 text-sm">
                  {(dataset.versions as Array<Record<string, unknown>>).slice(0, 12).map((row) => (
                    <li key={String(row.source_file_name)}>
                      {String(row.source_file_name)}
                      {row.is_latest_known_version ? " · latest" : ""} · {String(row.content_hash).slice(0, 8)}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {dataset.latest_capture ? (
              <p className="text-sm">
                Latest capture: {String((dataset.latest_capture as Record<string, unknown>).status)} ·
                discovered {(dataset.latest_capture as Record<string, unknown>).files_discovered}
              </p>
            ) : null}
          </div>
        )}
        {tab === "Fields" && <FieldTable rows={fields} empty="No physical fields registered. Cataloguing does not require a schema profile." />}
        {tab === "Dictionary" && (
          <FieldTable rows={fields} empty="No data-dictionary fields until the source is profiled." />
        )}
        {tab === "Files" && (
          <FileList
            rows={((dataset.files as Array<Record<string, unknown>>) || []).filter((row) => row.file_role === "CURRENT")}
            empty="No current file URL captured. Visit the publisher detail page on the next catalog scan."
          />
        )}
        {tab === "Archives" && (
          <FileList
            rows={((dataset.files as Array<Record<string, unknown>>) || []).filter((row) => row.file_role === "ARCHIVE")}
            empty="No archival versions listed on the publisher page."
          />
        )}
        {tab === "Glossary" && (
          <div className="grid gap-4">
            {glossary.length === 0 ? (
              <p className="text-muted">No glossary links yet. Terms are attached when fields are profiled.</p>
            ) : (
              glossary.map((term) => (
                <article key={String(term.slug)} className="rounded-lg border border-line bg-white p-5">
                  <h3 className="font-serif text-xl">{String(term.term)}</h3>
                  <p className="mt-2 text-sm text-muted">{String(term.definition)}</p>
                </article>
              ))
            )}
          </div>
        )}
        {tab === "Metrics" && (
          <List
            rows={metrics.map((row) => ({
              href: `/admin/metrics/${row.slug}`,
              title: row.display_name,
              note: row.role,
            }))}
            empty="No governed metrics are derived from this source yet."
          />
        )}
        {tab === "Entities" && (
          <p className="max-w-3xl text-muted">
            Regulated entity type: {String(dataset.regulated_entity_type || "unknown")}. Join to the Ontario Utility
            Master is available only after a MATCHED organization resolution.
          </p>
        )}
        {tab === "Potential Products" && (
          <List
            rows={(((dataset.potential_products as Array<Record<string, string>>) || []).map((row) => ({
              href: "/admin/products",
              title: row.name,
              note: `${row.status} · not a released commercial product`,
            })))}
            empty="No product opportunities linked. OEB sources are not commercial products in Increment 04."
          />
        )}
        {tab === "Quality" && (
          <p className="max-w-3xl text-muted">
            {String((dataset.quality as { note?: string } | undefined)?.note || "Quality is recorded at ingestion.")}
            {dataset.correction_notice ? ` Publisher note: ${String(dataset.correction_notice)}` : ""}
          </p>
        )}
        {tab === "Relationships" && (
          <RelationshipGraph
            focusId={dataset.slug}
            nodes={nodes}
            edges={relationships.map((edge) => ({
              from_id: edge.source_entity_id,
              to_id: edge.target_entity_id,
              relationship: edge.relationship_type,
            }))}
          />
        )}
        {tab === "Source" && (
          <dl className="grid max-w-3xl gap-4 text-sm">
            <Item label="Source URL" value={String(dataset.source_url || "unknown")} href={String(dataset.source_url || "")} />
            <Item
              label="Report description"
              value={String(dataset.report_description_url || "unknown")}
              href={String(dataset.report_description_url || "")}
            />
            <Item
              label="Public report directory"
              value={String(dataset.public_report_base_url || "unknown")}
              href={String(dataset.public_report_base_url || "")}
            />
            <Item label="Access method" value={String(dataset.access_method || "unknown")} />
            <Item label="Licence" value={String(dataset.licence_name || "unknown")} />
            <Item label="Identity key" value={String(dataset.identity_key || "unknown")} />
          </dl>
        )}
      </div>
    </div>
  );
}

function FileList({ rows, empty }: { rows: Array<Record<string, unknown>>; empty: string }) {
  if (!rows.length) return <p className="text-muted">{empty}</p>;
  return (
    <ul className="space-y-3 text-sm">
      {rows.map((row) => (
        <li key={String(row.url)} className="rounded-lg border border-line bg-white p-4">
          <p className="font-medium text-ink">{String(row.label || row.file_role)}</p>
          <p className="mt-1 break-all text-muted">{String(row.url)}</p>
          <p className="mt-2 text-xs uppercase tracking-wide text-muted">
            {String(row.file_type)} · {String(row.publication_date || row.publication_version || "date unknown")}
          </p>
        </li>
      ))}
    </ul>
  );
}

function FieldTable({ rows, empty }: { rows: Array<Record<string, unknown>>; empty: string }) {
  if (!rows.length) return <p className="text-muted">{empty}</p>;
  return (
    <div className="overflow-x-auto rounded-lg border border-line bg-white">
      <table className="min-w-full text-left text-sm">
        <thead className="border-b border-line text-muted">
          <tr>
            {["Source field", "Canonical", "Type", "Unit", "Role", "Source definition"].map((h) => (
              <th key={h} className="px-4 py-3 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={String(row.source_field_name)} className="border-b border-line/70 align-top">
              <td className="px-4 py-2">{String(row.source_field_name)}</td>
              <td className="px-4 py-2">{String(row.canonical_field_name)}</td>
              <td className="px-4 py-2">
                {String(row.physical_data_type)} → {String(row.canonical_data_type)}
              </td>
              <td className="px-4 py-2">{String(row.unit || "—")}</td>
              <td className="px-4 py-2">
                {row.is_key ? "key " : ""}
                {row.is_measure ? "measure" : ""}
                {row.is_dimension ? "dimension" : ""}
              </td>
              <td className="px-4 py-2 text-muted">{String(row.source_definition)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function List({
  rows,
  empty,
}: {
  rows: Array<{ href: string; title: string; note: string }>;
  empty: string;
}) {
  if (!rows.length) return <p className="text-muted">{empty}</p>;
  return (
    <div className="grid gap-3">
      {rows.map((row) => (
        <Link key={row.href} href={row.href} className="rounded-lg border border-line bg-white p-5 hover:border-teal">
          <div className="font-medium text-ink">{row.title}</div>
          <div className="mt-1 text-xs uppercase tracking-wide text-muted">{row.note}</div>
        </Link>
      ))}
    </div>
  );
}

function Item({ label, value, href }: { label: string; value: string; href?: string }) {
  return (
    <div>
      <dt className="text-muted">{label}</dt>
      <dd className="mt-1 break-all text-ink">
        {href && href.startsWith("http") ? (
          <a className="text-teal hover:underline" href={href}>
            {value}
          </a>
        ) : (
          value
        )}
      </dd>
    </div>
  );
}
