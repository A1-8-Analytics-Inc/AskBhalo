import { apiUrl } from "@/lib/api";

export default function CommercialOpenApiPage() {
  return (
    <div className="mx-auto max-w-6xl px-6 py-10">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Ask Bhalo API</p>
      <h1 className="mt-3 font-serif text-4xl">Commercial API documentation</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Finished Ask Bhalo data products only. This is the customer contract, not the operator platform.
      </p>
      <iframe
        title="Ask Bhalo commercial OpenAPI"
        src={apiUrl("/docs")}
        className="mt-8 min-h-[80vh] w-full rounded-lg border border-line bg-white"
      />
    </div>
  );
}
