"use client";

import {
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

function chartRows(rows: Array<Record<string, unknown>>, slug: string) {
  const chrono = [...rows].reverse();
  if (slug.includes("transmission_outage_capacity")) {
    return chrono.map((row, index) => ({
      label: `${String(row.interface_name || "").slice(0, 18)} ${String(row.publication_timestamp || "").slice(5, 16)}`,
      allIn: row.all_in_service_limit_mw == null ? null : Number(row.all_in_service_limit_mw),
      outage: row.outage_limit_mw == null ? null : Number(row.outage_limit_mw),
      reduction: row.capacity_reduction_mw == null ? null : Number(row.capacity_reduction_mw),
      i: index,
    }));
  }
  if (slug.includes("intertie_schedule_flow")) {
    return chrono.map((row, index) => ({
      label: `${String(row.market_date || "").slice(5)} H${row.hour_ending}`,
      importMw: row.scheduled_import_mw == null ? null : Number(row.scheduled_import_mw),
      exportMw: row.scheduled_export_mw == null ? null : Number(row.scheduled_export_mw),
      flow: row.actual_flow_mw == null ? null : Number(row.actual_flow_mw),
      i: index,
    }));
  }
  if (slug.includes("transmission_rights")) {
    return chrono.map((row, index) => ({
      label: String(row.path || row.auction_name || index),
      rights: row.rights_awarded_mw == null ? null : Number(row.rights_awarded_mw),
      mcp: row.auction_mcp == null ? null : Number(row.auction_mcp),
      ttc: row.forecast_ttc_mw == null ? null : Number(row.forecast_ttc_mw),
      i: index,
    }));
  }
  return chrono.map((row, index) => ({
    label: `${String(row.trading_date || row.year_month || index)} H${row.hour_ending || ""}`,
    prelim: row.preliminary_system_demand_mw == null ? null : Number(row.preliminary_system_demand_mw),
    finalMw: row.final_system_demand_mw == null ? null : Number(row.final_system_demand_mw),
    i: index,
  }));
}

function ChartBlock({ slug, rows }: { slug: string; rows: Array<Record<string, unknown>> }) {
  const data = chartRows(rows, slug).slice(-48);
  if (data.length === 0) return null;
  const title = slug.includes("transmission_outage_capacity")
    ? "All-in-service vs outage limit"
    : slug.includes("intertie_schedule_flow")
      ? "Scheduled import/export"
      : slug.includes("transmission_rights")
        ? "Rights awarded and MCP"
        : "Preliminary vs final tariff peak";
  return (
    <section className="mt-10">
      <h2 className="font-serif text-2xl">{title}</h2>
      <p className="mt-2 text-sm text-muted">Contextual chart. The table below is the data product.</p>
      <div className="mt-6 h-72 rounded-lg border border-line bg-white p-4">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="label" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
            <YAxis tick={{ fontSize: 11 }} />
            <Tooltip />
            <Legend />
            {"allIn" in data[0] ? <Line type="monotone" dataKey="allIn" stroke="#0f766e" dot={false} name="All-in-service MW" /> : null}
            {"outage" in data[0] ? <Line type="monotone" dataKey="outage" stroke="#111827" dot={false} name="Outage MW" /> : null}
            {"reduction" in data[0] ? <Line type="monotone" dataKey="reduction" stroke="#b45309" dot={false} name="Reduction MW" /> : null}
            {"importMw" in data[0] ? <Line type="monotone" dataKey="importMw" stroke="#0f766e" dot={false} name="Import MW" /> : null}
            {"exportMw" in data[0] ? <Line type="monotone" dataKey="exportMw" stroke="#111827" dot={false} name="Export MW" /> : null}
            {"rights" in data[0] ? <Line type="monotone" dataKey="rights" stroke="#0f766e" dot={false} name="Rights MW" /> : null}
            {"mcp" in data[0] ? <Line type="monotone" dataKey="mcp" stroke="#b45309" dot={false} name="MCP" /> : null}
            {"prelim" in data[0] ? <Line type="monotone" dataKey="prelim" stroke="#0f766e" dot={false} name="Preliminary MW" /> : null}
            {"finalMw" in data[0] ? <Line type="monotone" dataKey="finalMw" stroke="#111827" dot={false} name="Final MW" /> : null}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

export function TrackB1Experience({ slug, rows }: Props) {
  const columns = rows[0] ? Object.keys(rows[0]) : [];
  return (
    <>
      <ChartBlock slug={slug} rows={rows} />
      <section className="mt-10">
        <h2 className="font-serif text-2xl">Recent observations</h2>
        <p className="mt-2 text-sm text-muted">Live governed rows for this Track B1 product.</p>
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
                      <td key={column} className="whitespace-nowrap px-4 py-2">
                        {row[column] == null ? "—" : String(row[column])}
                      </td>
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
