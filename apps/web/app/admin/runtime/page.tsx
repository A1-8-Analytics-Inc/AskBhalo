import { AdminErrorBanner } from "@/components/admin-error-banner";
import { adminApiGet, frontendRuntime } from "@/lib/api";
import { BrowserOriginPanel } from "@/components/browser-origin-panel";

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="grid grid-cols-1 gap-1 border-b border-line py-3 sm:grid-cols-[220px_1fr] sm:items-baseline">
      <dt className="text-xs uppercase tracking-wide text-muted">{label}</dt>
      <dd className="font-mono text-sm">{value}</dd>
    </div>
  );
}

export default async function RuntimePage() {
  const frontend = frontendRuntime();
  let backend: Record<string, unknown> | null = null;
  let error: unknown = null;
  try {
    backend = await adminApiGet<Record<string, unknown>>("/internal/v1/admin/runtime");
  } catch (exc) {
    error = exc;
  }
  const usingTest = Boolean(backend?.using_test_database);

  return (
    <div className="mx-auto max-w-6xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Admin · System</p>
      <h1 className="mt-3 font-serif text-4xl">Runtime</h1>
      <p className="mt-3 max-w-3xl text-muted">
        Compare this panel in Chrome and the IDE browser. Both must show the same frontend
        origin, API base URL, database name, and migration head. Credentials are never shown.
      </p>
      {usingTest ? (
        <p className="mt-6 rounded-md border border-line bg-white p-4 text-sm">
          This API is connected to <strong>askbhalo_test</strong>. Local development must use{" "}
          <strong>askbhalo</strong>.
        </p>
      ) : null}
      <AdminErrorBanner error={error} />
      <section className="mt-10 rounded-lg border border-line bg-white p-6">
        <h2 className="font-serif text-2xl">Frontend</h2>
        <dl className="mt-4">
          <Row label="Build id" value={frontend.frontend_build_id} />
          <Row label="Package version" value={frontend.frontend_package_version} />
          <Row label="Mode" value={frontend.frontend_mode} />
          <Row label="Build timestamp" value={frontend.frontend_build_timestamp} />
          <Row label="API base URL" value={frontend.api_base_url} />
          <Row label="DEV admin identity" value={frontend.local_dev_admin ? "ASK_BHALO_DEV_ROLE=ADMIN" : "session cookie"} />
        </dl>
      </section>
      <section className="mt-6 rounded-lg border border-line bg-white p-6">
        <h2 className="font-serif text-2xl">Backend</h2>
        <dl className="mt-4">
          <Row label="Environment" value={String(backend?.environment || "unavailable")} />
          <Row label="Database name" value={String(backend?.database_name || "unavailable")} />
          <Row label="Using test database" value={backend ? String(usingTest) : "unavailable"} />
          <Row label="Migration head" value={String(backend?.migration_head || "unavailable")} />
          <Row label="API reachable" value={error ? "no" : "yes"} />
          <Row label="Frontend reachable" value="yes" />
          <Row label="Pipeline version" value={String(backend?.backend_pipeline_version || "unavailable")} />
          <Row label="Backend timestamp" value={String(backend?.backend_timestamp || "unavailable")} />
          <Row label="Database host" value={String(backend?.database_host || "unavailable")} />
          <Row label="API port" value={String(backend?.api_port || "unavailable")} />
          <Row label="CORS origins" value={Array.isArray(backend?.cors_origins) ? (backend.cors_origins as string[]).join(", ") : "unavailable"} />
        </dl>
      </section>
      <BrowserOriginPanel />
    </div>
  );
}
