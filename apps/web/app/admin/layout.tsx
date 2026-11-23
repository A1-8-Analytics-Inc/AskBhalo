import Link from "next/link";

export const ADMIN_NAV = [
  { href: "/admin", label: "Overview" },
  { href: "/admin/sources", label: "Publishers" },
  { href: "/admin/sources/ieso", label: "IESO Catalog" },
  { href: "/admin/sources/oeb", label: "OEB Catalog" },
  { href: "/admin/oeb-productization", label: "OEB Productization" },
  { href: "/admin/oeb-capture-runs", label: "OEB Capture Runs" },
  { href: "/admin/rrr-ingestions", label: "RRR Ingestions" },
  { href: "/admin/distributor-coverage", label: "Distributor Data Coverage" },
  { href: "/admin/distributor-metrics", label: "Distributor Metric Coverage" },
  { href: "/admin/distributor-certification", label: "Distributor Product Certification" },
  { href: "/admin/benchmark-coverage", label: "Benchmark Coverage" },
  { href: "/admin/zero-semantics", label: "Zero Semantics" },
  { href: "/admin/master-data/resolution", label: "Entity Resolution" },
  { href: "/admin/capture-runs", label: "Capture Runs" },
  { href: "/admin/ingestions", label: "Ingestions" },
  { href: "/admin/canonical-products", label: "Canonical Data Contracts" },
  { href: "/admin/portfolio", label: "Product Portfolio" },
  { href: "/admin/track-a", label: "Demand & Adequacy" },
  { href: "/admin/track-b1", label: "Transmission & Interties" },
  { href: "/admin/master-data/organizations", label: "Organizations" },
  { href: "/admin/master-data/aliases", label: "Utility Aliases" },
  { href: "/admin/master-data/rate-classes", label: "Rate Classes" },
  { href: "/admin/master-data/territories", label: "Service Territories" },
  { href: "/admin/master-data/resolution", label: "Resolution Queue" },
  { href: "/admin/dictionary", label: "Data Dictionary" },
  { href: "/admin/glossary", label: "Business Glossary" },
  { href: "/admin/metrics", label: "Metrics Registry" },
  { href: "/admin/formulas", label: "Metric Formula Registry" },
  { href: "/admin/settlement", label: "Settlement Crosswalk" },
  { href: "/admin/metrics-intelligence", label: "Metrics Intelligence Matrix" },
  { href: "/admin/lineage", label: "Lineage" },
  { href: "/admin/relationships", label: "Relationship Graph" },
  { href: "/admin/quality", label: "Data Quality" },
  { href: "/admin/schema-drift", label: "Schema Drift" },
  { href: "/admin/reconciliation", label: "Reconciliation" },
  { href: "/admin/products", label: "Product Registry" },
  { href: "/admin/product-health", label: "Product Health" },
  { href: "/admin/consumer-products", label: "Consumer Products" },
  { href: "/admin/reproducibility", label: "Reproducibility Matrix" },
  { href: "/admin/prohibited", label: "Prohibited Calculations" },
  { href: "/admin/dependencies", label: "Product Dependency Matrix" },
  { href: "/admin/docs", label: "API Explorer" },
  { href: "/admin/runtime", label: "System / Runtime" },
];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <div>
      <div className="border-b border-line bg-white">
        <div className="mx-auto max-w-6xl px-6 py-3">
          <p className="text-xs uppercase tracking-[0.22em] text-teal">Ask Bhalo operators</p>
          <nav className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-sm text-muted">
            {ADMIN_NAV.map((item) => (
              <Link key={item.href} href={item.href} className="hover:text-ink">
                {item.label}
              </Link>
            ))}
          </nav>
        </div>
      </div>
      {children}
    </div>
  );
}
