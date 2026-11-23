import Link from "next/link";
import { apiGet } from "@/lib/api";

type PublicProduct = {
  id: string;
  name: string;
  status?: string;
  description?: string;
  attribution?: string;
};

const HOURLY_FIELDS = [
  ["timestamp", "datetime", "Observation timestamp"],
  ["ontario_demand_mw", "decimal", "Governed Ontario demand"],
  ["market_demand_mw", "decimal", "Governed market demand"],
  ["quality_status", "string", "Published data quality state"],
];

const DAILY_FIELDS = [
  ["date", "date", "Market date"],
  ["average_demand_mw", "decimal", "Average Ontario demand"],
  ["peak_demand_mw", "decimal", "Peak Ontario demand"],
  ["minimum_demand_mw", "decimal", "Minimum Ontario demand"],
];

export default async function DevelopersPage() {
  let product: PublicProduct | null = null;
  try {
    const payload = await apiGet<{ data: PublicProduct[] }>("/api/v1/products");
    product =
      payload.data.find((item) => item.id === "energy.ontario.electricity_demand") ?? payload.data[0] ?? null;
  } catch {
    product = null;
  }

  return (
    <div className="mx-auto max-w-5xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Ask Bhalo API</p>
      <h1 className="mt-3 font-serif text-4xl">Ask Bhalo API</h1>
      <p className="mt-4 max-w-3xl text-lg leading-8 text-muted">
        Identify with <code>X-API-Key</code> or <code>Authorization: Bearer</code>.{" "}
        <code>GET /api/v1/products</code> lists commercially visible products, including those whose data APIs are not yet live.
        Historical access for live series is determined by your account.
      </p>

      <nav className="mt-8 flex flex-wrap gap-4 text-sm">
        <Link href="/developers" className="text-ink">
          Documentation
        </Link>
        <Link href="/developers/docs" className="text-muted hover:text-ink">
          OpenAPI
        </Link>
        <Link href="/developers/keys" className="text-muted hover:text-ink">
          API Keys
        </Link>
        <Link href="/developers/usage" className="text-muted hover:text-ink">
          Usage
        </Link>
        <Link href="/data-products" className="text-muted hover:text-ink">
          Products
        </Link>
      </nav>

      <section className="mt-14">
        <h2 className="font-serif text-3xl">Ontario Electricity Demand</h2>
        <p className="mt-4 max-w-3xl leading-7 text-muted">
          {product?.description ||
            "Hourly Ontario and market electricity demand, published as a governed Ask Bhalo data product."}
        </p>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-muted">
          {product?.attribution ||
            "Built from authoritative public energy data and transformed, validated and governed by Ask Bhalo."}
        </p>

        <h3 className="mt-10 font-serif text-2xl">Endpoint</h3>
        <pre className="mt-4 overflow-x-auto rounded-lg bg-ink p-5 text-sm text-paper">
{`GET /api/v1/products/energy.ontario.electricity_demand/data`}
        </pre>

        <h3 className="mt-10 font-serif text-2xl">Example</h3>
        <pre className="mt-4 overflow-x-auto rounded-lg bg-ink p-5 text-sm text-paper">
{`GET /api/v1/products/energy.ontario.electricity_demand/data
    ?start_date=2026-08-01
    &end_date=2026-08-25
    &granularity=hourly`}
        </pre>
        <pre className="mt-4 overflow-x-auto rounded-lg bg-ink p-5 text-sm text-paper">
{`GET /api/v1/products/energy.ontario.electricity_demand/data
    ?granularity=daily
    &fields=date,average_demand_mw,peak_demand_mw`}
        </pre>

        <h3 className="mt-10 font-serif text-2xl">Available granularities</h3>
        <p className="mt-3 text-muted">Hourly · Daily · Monthly · Annual</p>

        <h3 className="mt-10 font-serif text-2xl">Response fields</h3>
        <p className="mt-3 text-sm text-muted">Hourly</p>
        <div className="mt-3 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>
                {["Field", "Type", "Description"].map((heading) => (
                  <th key={heading} className="px-4 py-3 font-medium">
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {HOURLY_FIELDS.map(([field, type, description]) => (
                <tr key={field} className="border-b border-line/70">
                  <td className="px-4 py-2 font-mono text-xs">{field}</td>
                  <td className="px-4 py-2">{type}</td>
                  <td className="px-4 py-2 text-muted">{description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-6 text-sm text-muted">Daily</p>
        <div className="mt-3 overflow-x-auto rounded-lg border border-line bg-white">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>
                {["Field", "Type", "Description"].map((heading) => (
                  <th key={heading} className="px-4 py-3 font-medium">
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {DAILY_FIELDS.map(([field, type, description]) => (
                <tr key={field} className="border-b border-line/70">
                  <td className="px-4 py-2 font-mono text-xs">{field}</td>
                  <td className="px-4 py-2">{type}</td>
                  <td className="px-4 py-2 text-muted">{description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <h3 className="mt-10 font-serif text-2xl">Downloads</h3>
        <pre className="mt-4 overflow-x-auto rounded-lg bg-ink p-5 text-sm text-paper">
{`GET /api/v1/products/energy.ontario.electricity_demand/download?format=csv

GET /api/v1/products/energy.ontario.electricity_demand/download?format=parquet`}
        </pre>
      </section>
    </div>
  );
}
