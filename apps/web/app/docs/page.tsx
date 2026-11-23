import Link from "next/link";

export default function DocsPage() {
  return (
    <div className="mx-auto max-w-3xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Documentation</p>
      <h1 className="mt-3 font-serif text-4xl">Product documentation</h1>
      <p className="mt-4 leading-7 text-muted">
        Ask Bhalo publishes governed, analysis-ready Canadian data products. Use the API to consume
        the commercial product contract, not upstream publisher reports.
      </p>
      <ul className="mt-8 space-y-4 text-sm">
        <li className="border-b border-line pb-3">
          <Link href="/data-products/energy.ontario.electricity_demand" className="font-medium text-ink hover:underline">
            Ontario Electricity Demand
          </Link>
          <div className="text-muted">Product overview, coverage, and downloads</div>
        </li>
        <li className="border-b border-line pb-3">
          <Link href="/developers" className="font-medium text-ink hover:underline">
            Developers
          </Link>
          <div className="text-muted">Commercial API and query examples</div>
        </li>
        <li className="border-b border-line pb-3">
          <Link href="/terms" className="font-medium text-ink hover:underline">
            Terms
          </Link>
          <div className="text-muted">Terms of use for Ask Bhalo data products</div>
        </li>
        <li className="border-b border-line pb-3">
          <Link href="/privacy" className="font-medium text-ink hover:underline">
            Privacy
          </Link>
          <div className="text-muted">Privacy practices</div>
        </li>
      </ul>
    </div>
  );
}
