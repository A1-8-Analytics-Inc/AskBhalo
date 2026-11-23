import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet } from "@/lib/api";

export default async function ZeroSemanticsPage() {
  let snapshot: Record<string, unknown> = {};
  let error: unknown = null;
  try {
    snapshot = await adminApiGet<Record<string, unknown>>("/internal/v1/admin/oeb-productization");
  } catch (exc) {
    error = exc;
  }
  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · OEB Wave 1</p>
      <h1 className="mt-3 font-serif text-4xl">Zero Semantics</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Where OEB populated blanks with zeros, Ask Bhalo retains 0 and records UNKNOWN_ZERO_ORIGIN.
        Those zeros are not labelled REPORTED_ZERO.
      </p>
      <AdminErrorBanner error={error} />
      <dl className="mt-10 grid gap-4 sm:grid-cols-2 text-sm">
        <div><dt className="text-muted">Blank-to-zero values</dt><dd className="mt-1 font-serif text-2xl">{String(snapshot.blank_to_zero_values ?? "—")}</dd></div>
        <div><dt className="text-muted">Zero origin</dt><dd className="mt-1 font-serif text-2xl">{String(snapshot.zero_semantics || "UNKNOWN")}</dd></div>
        <div><dt className="text-muted">Publisher transformation</dt><dd className="mt-1 font-serif text-2xl">{String(snapshot.publisher_transformation || "—")}</dd></div>
      </dl>
    </div>
  );
}
