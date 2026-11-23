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
  maeMw?: number | null;
  vintageSelector?: string | null;
};

function chartRows(rows: Array<Record<string, unknown>>, slug: string) {
  const chrono = [...rows].reverse();
  if (slug.includes("average_demand_forecast")) {
    return chrono.map((row, index) => ({
      label: `${String(row.delivery_date || "").slice(5)} H${row.delivery_hour}`,
      forecast: Number(row.forecast_average_demand_mw),
      actual: row.actual_average_demand_mw == null ? null : Number(row.actual_average_demand_mw),
      error: row.average_forecast_error_mw == null ? null : Number(row.average_forecast_error_mw),
      i: index,
    }));
  }
  if (slug.includes("peak_demand_forecast")) {
    return chrono.map((row, index) => ({
      label: `${String(row.delivery_date || "").slice(5)} H${row.delivery_hour}`,
      forecast: Number(row.forecast_peak_demand_mw),
      actual: row.actual_peak_demand_mw == null ? null : Number(row.actual_peak_demand_mw),
      error: row.peak_forecast_error_mw == null ? null : Number(row.peak_forecast_error_mw),
      i: index,
    }));
  }
  if (slug.includes("revision_tracker")) {
    return chrono.map((row, index) => ({
      label: String(row.forecast_created_at || "").slice(0, 16).replace("T", " "),
      forecast: Number(row.forecast_value),
      first: row.first_available_forecast == null ? null : Number(row.first_available_forecast),
      lastPre: row.last_pre_delivery_forecast == null ? null : Number(row.last_pre_delivery_forecast),
      actual: row.actual_value == null ? null : Number(row.actual_value),
      i: index,
    }));
  }
  if (slug.includes("adequacy_forecast_vs_realized")) {
    return chrono.map((row, index) => ({
      label: `${String(row.delivery_date || "").slice(5)} H${row.delivery_hour}`,
      demand: Number(row.forecast_average_demand_mw),
      actual: row.actual_average_demand_mw == null ? null : Number(row.actual_average_demand_mw),
      excess: row.forecast_capacity_excess_shortfall_mw == null ? null : Number(row.forecast_capacity_excess_shortfall_mw),
      i: index,
    }));
  }
  if (slug.includes("fsa_small_customer")) {
    return chrono.map((row, index) => ({
      label: `${String(row.consumption_date || "").slice(5)} H${row.hour_ending || ""}`,
      kwh: row.total_consumption_kwh == null ? null : Number(row.total_consumption_kwh),
      i: index,
    }));
  }
  return chrono.map((row, index) => ({
    label: String(row.year_month || row.sector_id || index),
    mwh: row.industrial_sector_load_mwh == null ? null : Number(row.industrial_sector_load_mwh),
    sectorGrowth: row.sector_mom_growth_pct == null ? null : Number(row.sector_mom_growth_pct),
    demandGrowth: row.ontario_demand_mom_growth_pct == null ? null : Number(row.ontario_demand_mom_growth_pct),
    i: index,
  }));
}

function ChartBlock({ slug, rows }: { slug: string; rows: Array<Record<string, unknown>> }) {
  const data = chartRows(rows, slug).slice(-48);
  if (data.length === 0) return null;
  const title =
    slug.includes("average_demand_forecast") ? "Forecast vs actual average demand"
    : slug.includes("peak_demand_forecast") ? "Peak forecast vs actual"
    : slug.includes("revision_tracker") ? "Forecast vintage trajectory"
    : slug.includes("adequacy_forecast_vs_realized") ? "Forecast demand and capacity excess/shortfall"
    : slug.includes("fsa_small_customer") ? "FSA consumption trend"
    : "Sector load and growth";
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
            {"forecast" in data[0] ? <Line type="monotone" dataKey="forecast" stroke="#0f766e" dot={false} name="Forecast" /> : null}
            {"actual" in data[0] ? <Line type="monotone" dataKey="actual" stroke="#111827" dot={false} name="Actual" /> : null}
            {"error" in data[0] ? <Line type="monotone" dataKey="error" stroke="#b45309" dot={false} name="Error" /> : null}
            {"excess" in data[0] ? <Line type="monotone" dataKey="excess" stroke="#7c3aed" dot={false} name="Capacity excess/shortfall" /> : null}
            {"kwh" in data[0] ? <Line type="monotone" dataKey="kwh" stroke="#0f766e" dot={false} name="kWh" /> : null}
            {"mwh" in data[0] ? <Line type="monotone" dataKey="mwh" stroke="#0f766e" dot={false} name="Sector MWh" /> : null}
            {"sectorGrowth" in data[0] ? <Line type="monotone" dataKey="sectorGrowth" stroke="#b45309" dot={false} name="Sector MoM %" /> : null}
            {"demandGrowth" in data[0] ? <Line type="monotone" dataKey="demandGrowth" stroke="#111827" dot={false} name="Ontario Demand MoM %" /> : null}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

export function TrackAExperience({ slug, rows, maeMw, vintageSelector }: Props) {
  const columns = rows[0] ? Object.keys(rows[0]) : [];
  return (
    <>
      <ChartBlock slug={slug} rows={rows} />
      <section className="mt-10">
        <h2 className="font-serif text-2xl">Recent observations</h2>
        <p className="mt-2 text-sm text-muted">
          Live governed rows. {vintageSelector ? `Vintage selector: ${vintageSelector}.` : ""}{" "}
          {maeMw != null ? `MAE ${Number(maeMw).toLocaleString()} MW.` : ""}
        </p>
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
