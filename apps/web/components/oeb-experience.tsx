"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

type Props = {
  slug: string;
  rows: Array<Record<string, unknown>>;
};

function ChartBlock({ slug, rows }: Props) {
  const chrono = [...rows].reverse();
  if (slug.includes("electricity_distributor_profile")) {
    const data = chrono.slice(0, 20).map((row) => ({
      label: String(row.organization || "").slice(0, 18),
      years: row.latest_reporting_year == null ? null : Number(row.latest_reporting_year),
    }));
    if (!data.length) return null;
    return (
      <section className="mt-10">
        <h2 className="font-serif text-2xl">Distributor reporting coverage</h2>
        <p className="mt-2 text-sm text-muted">Latest reporting year by distributor. Not a size score.</p>
        <div className="mt-6 h-72 rounded-lg border border-line bg-white p-4">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="label" tick={{ fontSize: 10 }} interval={0} angle={-30} textAnchor="end" height={70} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="years" fill="#0f766e" name="Latest year" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    );
  }
  if (slug.includes("customer_connection")) {
    const data = chrono.map((row, index) => ({
      label: `${row.reporting_year} ${String(row.rate_class || "").slice(0, 12)}`,
      count: row.total_count == null ? null : Number(row.total_count),
      mix: row.rate_class_mix_pct == null ? null : Number(row.rate_class_mix_pct),
      i: index,
    }));
    return <Trend title="Customers / connections" data={data} a="count" aName="Count" b="mix" bName="Mix %" />;
  }
  if (slug.includes("demand_consumption")) {
    const data = chrono.map((row, index) => ({
      label: `${row.reporting_year} ${String(row.rate_class || "").slice(0, 12)}`,
      kwh: row.consumption_kwh == null ? null : Number(row.consumption_kwh),
      kw: row.demand_kw == null ? null : Number(row.demand_kw),
      i: index,
    }));
    return <Trend title="Consumption and demand" data={data} a="kwh" aName="kWh" b="kw" bName="kW" />;
  }
  if (slug.includes("reliability") || slug.includes("interruption_cause")) {
    const data = chrono.map((row, index) => ({
      label: `${row.reporting_year} ${String(row.cause || "").slice(0, 14)}`,
      saidi: row.saidi == null ? null : Number(row.saidi),
      saifi: row.saifi == null ? null : Number(row.saifi),
      share: row.cause_share_pct == null ? null : Number(row.cause_share_pct),
      i: index,
    }));
    const isCause = slug.includes("interruption_cause");
    return isCause
      ? <Trend title="Cause composition" data={data} a="share" aName="Cause share %" />
      : <Trend title="SAIDI / SAIFI" data={data} a="saidi" aName="SAIDI" b="saifi" bName="SAIFI" />;
  }
  if (slug.includes("service_quality")) {
    const data = chrono.map((row, index) => ({
      label: `${row.reporting_year} ${String(row.measure || "").slice(0, 16)}`,
      value: row.value == null ? null : Number(row.value),
      i: index,
    }));
    return <Trend title="Service-quality measures" data={data} a="value" aName="Percent" />;
  }
  const data = chrono.map((row, index) => ({
    label: `${row.reporting_year} ${String(row.organization || "").slice(0, 14)}`,
    value: row.organization_value == null ? null : Number(row.organization_value),
    median: row.peer_median == null ? null : Number(row.peer_median),
    percentile: row.peer_percentile == null ? null : Number(row.peer_percentile),
    i: index,
  }));
  return <Trend title="Distributor vs peer median" data={data} a="value" aName="Value" b="median" bName="Peer median" />;
}

function Trend({
  title,
  data,
  a,
  aName,
  b,
  bName,
}: {
  title: string;
  data: Array<Record<string, unknown>>;
  a: string;
  aName: string;
  b?: string;
  bName?: string;
}) {
  if (data.length === 0) return null;
  return (
    <section className="mt-10">
      <h2 className="font-serif text-2xl">{title}</h2>
      <p className="mt-2 text-sm text-muted">Contextual chart. The table below is the data product. No weighted score.</p>
      <div className="mt-6 h-72 rounded-lg border border-line bg-white p-4">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data.slice(-48)}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="label" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
            <YAxis tick={{ fontSize: 11 }} />
            <Tooltip />
            <Legend />
            <Line type="monotone" dataKey={a} stroke="#0f766e" dot={false} name={aName} />
            {b ? <Line type="monotone" dataKey={b} stroke="#111827" dot={false} name={bName} /> : null}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

export function OebExperience({ slug, rows }: Props) {
  const columns = rows[0] ? Object.keys(rows[0]) : [];
  return (
    <>
      <ChartBlock slug={slug} rows={rows} />
      <section className="mt-10">
        <h2 className="font-serif text-2xl">Recent observations</h2>
        <p className="mt-2 text-sm text-muted">Live governed annual rows. Native OEB grain is not monthly.</p>
        <div className="mt-6 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>
                {columns.map((column) => (
                  <th key={column} className="whitespace-nowrap px-4 py-3 font-medium">{column}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr>
                  <td className="px-4 py-6 text-muted" colSpan={Math.max(columns.length, 1)}>
                    No observations in the entitled window.
                  </td>
                </tr>
              ) : (
                rows.map((row, index) => (
                  <tr key={index} className="border-b border-line/70">
                    {columns.map((column) => (
                      <td key={column} className="whitespace-nowrap px-4 py-2">{String(row[column] ?? "—")}</td>
                    ))}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
