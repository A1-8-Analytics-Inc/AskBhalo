export default function DeveloperKeysPage() {
  return (
    <div className="mx-auto max-w-3xl px-6 py-14">
      <p className="text-xs uppercase tracking-[0.22em] text-teal">Developers</p>
      <h1 className="mt-3 font-serif text-4xl">API Keys</h1>
      <p className="mt-4 leading-7 text-muted">
        Authenticated customers will create and revoke API keys here. Historical access is determined
        by your account. Billing is not enabled in this release.
      </p>
    </div>
  );
}
