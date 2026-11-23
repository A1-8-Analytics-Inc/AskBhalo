import Link from "next/link";
import { apiGet, apiUrl } from "@/lib/api";
import { TrackAExperience } from "@/components/track-a-experience";
import { TrackB1Experience } from "@/components/track-b1-experience";
import { OebExperience } from "@/components/oeb-experience";

const TRACK_A_SLUGS = new Set([
  "energy.ontario.average_demand_forecast_performance",
  "energy.ontario.peak_demand_forecast_performance",
  "energy.ontario.demand_forecast_revision_tracker",
  "energy.ontario.adequacy_forecast_vs_realized_demand",
  "energy.ontario.fsa_small_customer_load_intelligence",
  "energy.ontario.industrial_electricity_activity",
]);

const TRACK_B1_SLUGS = new Set([
  "energy.ontario.intertie_schedule_flow_limit_utilization",
  "energy.ontario.transmission_outage_capacity_impact",
  "energy.ontario.transmission_rights_auction_and_congestion_value",
  "energy.ontario.transmission_peak_and_network_charge_intelligence",
]);

const TRACK_OEB_SLUGS = new Set([
  "energy.ontario.electricity_distributor_profile",
  "energy.ontario.distributor_customer_connection_intelligence",
  "energy.ontario.distributor_demand_consumption_intelligence",
  "energy.ontario.distributor_reliability_intelligence",
  "energy.ontario.distributor_service_quality_intelligence",
  "energy.ontario.distributor_interruption_cause_intelligence",
  "energy.ontario.distributor_performance_benchmark_data",
]);

type RelatedProduct = {
  slug: string;
  name: string;
  status?: string;
  product_family?: string;
};

type PublicProduct = {
  id: string;
  slug?: string;
  name: string;
  status?: string;
  status_badge?: string;
  description?: string;
  attribution?: string;
  lifecycle?: string;
  product_family?: string;
  expected_grain?: string;
  grain?: string;
  customer_problem?: string;
  intended_users?: string;
  published_measures?: string[];
  ieso_equation_relationships?: string[];
  derived_measures?: string[];
  modelled_measures?: string[];
  known_limitations?: string;
  methodology?: string;
  history_availability?: string;
  last_updated?: string | null;
  related_products?: RelatedProduct[];
  product_available_start?: string | null;
  product_available_end?: string | null;
  freshness?: string | null;
  build_status?: {
    defined?: boolean;
    being_built?: boolean;
    blocked?: boolean;
    customers_will_receive?: string;
  };
  data_available?: boolean;
  api_available?: boolean;
  download_available?: boolean;
};

type PublicEnvelope = {
  product?: string;
  granularity?: string;
  vintage_selector?: string;
  mae_mw?: number | null;
  coverage?: { available_start?: string; available_end?: string };
  data: Array<Record<string, unknown>>;
};

function MeasureList({ label, items }: { label: string; items?: string[] }) {
  if (!items || items.length === 0) {
    return (
      <div>
        <dt className="text-muted">{label}</dt>
        <dd className="mt-1 text-muted">None</dd>
      </div>
    );
  }
  return (
    <div>
      <dt className="text-muted">{label}</dt>
      <dd className="mt-1">
        <ul className="list-disc pl-5">
          {items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </dd>
    </div>
  );
}

export default async function CustomerProductPage({ params }: { params: { slug: string } }) {
  const slug = params.slug;
  let product: PublicProduct | null = null;
  try {
    product = await apiGet<PublicProduct>(`/api/v1/products/${slug}`);
  } catch {
    product = null;
  }
  if (!product) {
    return (
      <div className="mx-auto max-w-6xl px-6 py-16">
        <h1 className="font-serif text-3xl">Product unavailable</h1>
        <p className="mt-3 text-muted">Start the API to view this Ask Bhalo data product.</p>
      </div>
    );
  }

  const dataAvailable = Boolean(product.data_available);
  const apiAvailable = Boolean(product.api_available);
  const downloadAvailable = Boolean(product.download_available);
  const isTrackA = TRACK_A_SLUGS.has(product.slug || slug);
  const isTrackB1 = TRACK_B1_SLUGS.has(product.slug || slug);
  const isOeb = TRACK_OEB_SLUGS.has(product.slug || slug);
  let hourly: PublicEnvelope | null = null;
  if (apiAvailable) {
    try {
      const grain = isOeb ? "annual" : isTrackA && slug.includes("industrial") ? "monthly" : "hourly";
      const query = new URLSearchParams({ granularity: grain, limit: "48" });
      if (
        slug.includes("average_demand_forecast") ||
        slug.includes("peak_demand_forecast") ||
        slug.includes("adequacy_forecast_vs_realized")
      ) {
        query.set("evaluation_state", "EVALUATED_COMPLETE");
      }
      hourly = await apiGet<PublicEnvelope>(`/api/v1/products/${slug}/data?${query.toString()}`);
    } catch {
      hourly = null;
    }
  }
  const rows = hourly?.data || [];
  const badge = product.status_badge || product.status || "Coming Soon";
  const build = product.build_status || {};
  const availableStart = product.product_available_start || hourly?.coverage?.available_start;
  const availableEnd = product.product_available_end || hourly?.coverage?.available_end;

  return (
    <div className="mx-auto max-w-6xl px-6 py-12">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Ask Bhalo data product</p>
      <div className="mt-3 flex flex-wrap items-end justify-between gap-6">
        <div>
          <div className="flex flex-wrap gap-2 text-xs uppercase tracking-wide text-muted">
            <span className="rounded-full border border-line px-2 py-0.5">{badge}</span>
            {product.product_family ? (
              <span className="rounded-full border border-line px-2 py-0.5">{product.product_family}</span>
            ) : null}
          </div>
          <h1 className="mt-3 font-serif text-4xl">{product.name}</h1>
          <p className="mt-4 max-w-3xl leading-7 text-muted">{product.description}</p>
          {product.attribution ? <p className="mt-3 max-w-3xl text-sm text-muted">{product.attribution}</p> : null}
        </div>
        {downloadAvailable ? (
          <div className="flex gap-3">
            <a href={apiUrl(`/api/v1/products/${slug}/download?format=csv`)} className="rounded-md border border-line px-4 py-2 text-sm">
              CSV
            </a>
            <a href={apiUrl(`/api/v1/products/${slug}/download?format=parquet`)} className="rounded-md bg-teal px-4 py-2 text-sm text-paper">
              Parquet
            </a>
          </div>
        ) : null}
      </div>

      {!dataAvailable ? (
        <section className="mt-10 rounded-lg border border-line bg-white p-8">
          <p className="text-xs uppercase tracking-[0.18em] text-teal">Coming Soon</p>
          <h2 className="mt-2 font-serif text-2xl">{badge}</h2>
          <p className="mt-3 max-w-3xl text-muted">
            This product is commercially listed. Data, API, and downloads are not available yet.
            Early access will be offered as pipelines complete.
          </p>
          <ul className="mt-5 space-y-2 text-sm text-muted">
            <li>Defined: product contract, grain, and measures are registered.</li>
            <li>Being built: {build.being_built ? "pipeline work is queued against the published contract." : "not in active data build."}</li>
            <li>Blocked: {build.blocked ? "required public source publications are not yet in the Ask Bhalo pipeline." : "no source-ingest block on the commercial listing."}</li>
            <li>Customers will receive: {build.customers_will_receive}</li>
          </ul>
          <div className="mt-6 flex flex-wrap gap-3">
            <button type="button" disabled className="rounded-md border border-line px-4 py-2 text-sm text-muted">
              Request Early Access
            </button>
            <button type="button" disabled className="rounded-md border border-line px-4 py-2 text-sm text-muted">
              Notify Me
            </button>
            <button type="button" disabled className="rounded-md border border-line px-4 py-2 text-sm text-muted">
              Join Waitlist
            </button>
          </div>
        </section>
      ) : null}

      <section className="mt-10">
        <h2 className="font-serif text-2xl">Overview</h2>
        <dl className="mt-6 grid gap-4 border-y border-line py-6 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <dt className="text-muted">Status</dt>
            <dd className="mt-1">{badge}</dd>
          </div>
          <div>
            <dt className="text-muted">Product family</dt>
            <dd className="mt-1">{product.product_family || "—"}</dd>
          </div>
          <div>
            <dt className="text-muted">Available history</dt>
            <dd className="mt-1">{availableStart && availableEnd ? `${availableStart} → ${availableEnd}` : (product.history_availability || "—")}</dd>
          </div>
          <div>
            <dt className="text-muted">Latest available data</dt>
            <dd className="mt-1">{availableEnd || product.last_updated || "—"}</dd>
          </div>
          <div>
            <dt className="text-muted">Native grain</dt>
            <dd className="mt-1">{product.expected_grain || product.grain || "—"}</dd>
          </div>
          <div>
            <dt className="text-muted">Freshness</dt>
            <dd className="mt-1">{product.freshness || "—"}</dd>
          </div>
          <div>
            <dt className="text-muted">Data available</dt>
            <dd className="mt-1">{dataAvailable ? "Yes" : "No"}</dd>
          </div>
          <div>
            <dt className="text-muted">API available</dt>
            <dd className="mt-1">{apiAvailable ? "Yes" : "No"}</dd>
          </div>
          <div>
            <dt className="text-muted">Download available</dt>
            <dd className="mt-1">{downloadAvailable ? "Yes" : "No"}</dd>
          </div>
        </dl>
      </section>

      <section className="mt-10 grid gap-8 lg:grid-cols-2">
        <div>
          <h2 className="font-serif text-2xl">What this product answers</h2>
          <p className="mt-3 text-sm leading-7 text-muted">{product.customer_problem || product.description}</p>
        </div>
        <div>
          <h2 className="font-serif text-2xl">Intended users</h2>
          <p className="mt-3 text-sm leading-7 text-muted">{product.intended_users || "—"}</p>
        </div>
      </section>

      <section className="mt-10">
        <h2 className="font-serif text-2xl">Data coverage</h2>
        <p className="mt-3 max-w-3xl text-sm leading-7 text-muted">
          {product.history_availability || "Coverage is published with the product’s first data release."}
        </p>
        {product.last_updated ? (
          <p className="mt-2 text-sm text-muted">Last updated {String(product.last_updated).slice(0, 10)}.</p>
        ) : null}
      </section>

      <section className="mt-10">
        <h2 className="font-serif text-2xl">Measures</h2>
        <p className="mt-3 max-w-3xl text-sm leading-7 text-muted">
          [P] is published by the source (IESO or OEB). [E] is an official IESO-defined equation. [D] is calculated
          deterministically by Ask Bhalo. [M] would be Ask Bhalo modelled intelligence; none are published today.
        </p>
        <dl className="mt-6 grid gap-6 text-sm lg:grid-cols-2">
          <MeasureList label="Published [P] measures" items={product.published_measures} />
          <MeasureList label="IESO-equation [E] relationships" items={product.ieso_equation_relationships} />
          <MeasureList label="Ask Bhalo-derived [D] measures" items={product.derived_measures} />
          <MeasureList label="Modelled [M] measures" items={product.modelled_measures} />
        </dl>
      </section>

      <section className="mt-10">
        <h2 className="font-serif text-2xl">Methodology</h2>
        <p className="mt-3 max-w-3xl text-sm leading-7 text-muted">{product.methodology || "Governed Ask Bhalo transformation of public energy data."}</p>
      </section>

      <section className="mt-10">
        <h2 className="font-serif text-2xl">Availability</h2>
        <p className="mt-3 max-w-3xl text-sm leading-7 text-muted">
          Data {dataAvailable ? "is" : "is not"} available. API {apiAvailable ? "is" : "is not"} available.
          Downloads {downloadAvailable ? "are" : "are not"} available.
        </p>
      </section>

      <section className="mt-10">
        <h2 className="font-serif text-2xl">API / Download</h2>
        {apiAvailable ? (
          <p className="mt-3 text-sm text-muted">
            Use the product data API and CSV/Parquet downloads. Historical access is determined by your account.{" "}
            <Link href="/developers" className="text-teal hover:underline">
              API documentation
            </Link>
          </p>
        ) : (
          <p className="mt-3 text-sm text-muted">
            The data and download APIs will open with the first governed release. Catalogue metadata is already available
            at <code>GET /api/v1/products/{slug}</code>.
          </p>
        )}
      </section>

      <section className="mt-10">
        <h2 className="font-serif text-2xl">Known limitations</h2>
        <p className="mt-3 max-w-3xl text-sm leading-7 text-muted">{product.known_limitations || "—"}</p>
      </section>

      {(product.related_products || []).length > 0 ? (
        <section className="mt-10">
          <h2 className="font-serif text-2xl">Related products</h2>
          <div className="mt-5 grid gap-4 md:grid-cols-2">
            {product.related_products?.map((related) => (
              <Link
                key={related.slug}
                href={`/data-products/${related.slug}`}
                className="rounded-lg border border-line bg-white p-5 hover:border-teal"
              >
                <p className="text-xs uppercase tracking-wide text-muted">{related.status}</p>
                <p className="mt-2 font-serif text-xl">{related.name}</p>
                <p className="mt-1 text-sm text-muted">{related.product_family}</p>
              </Link>
            ))}
          </div>
        </section>
      ) : null}

      {apiAvailable && isTrackA ? (
        <TrackAExperience
          slug={slug}
          rows={rows}
          maeMw={hourly?.mae_mw}
          vintageSelector={hourly?.vintage_selector}
        />
      ) : null}

      {apiAvailable && isTrackB1 ? (
        <TrackB1Experience slug={slug} rows={rows} />
      ) : null}

      {apiAvailable && isOeb ? (
        <OebExperience slug={slug} rows={rows} />
      ) : null}

      {apiAvailable && !isTrackA && !isTrackB1 && !isOeb ? (
        <section className="mt-10">
          <h2 className="font-serif text-2xl">Recent observations</h2>
          <p className="mt-2 text-sm text-muted">Live governed rows for this product.</p>
          <div className="mt-6 overflow-x-auto rounded-lg border border-line bg-white">
            <table className="min-w-full text-left text-sm">
              <thead className="border-b border-line text-muted">
                <tr>
                  {["Timestamp", "Ontario MW", "Market MW", "Quality"].map((h) => (
                    <th key={h} className="px-4 py-3 font-medium">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 ? (
                  <tr>
                    <td className="px-4 py-6 text-muted" colSpan={4}>No observations in the entitled window.</td>
                  </tr>
                ) : (
                  rows.map((row, index) => (
                    <tr key={String(row.timestamp || index)} className="border-b border-line/70">
                      <td className="px-4 py-2">{String(row.timestamp || "—").slice(0, 19).replace("T", " ")}</td>
                      <td className="px-4 py-2">{Number(row.ontario_demand_mw).toLocaleString()}</td>
                      <td className="px-4 py-2">{Number(row.market_demand_mw).toLocaleString()}</td>
                      <td className="px-4 py-2 capitalize">{String(row.quality_status || "—")}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
    </div>
  );
}
