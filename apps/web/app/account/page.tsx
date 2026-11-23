import { Suspense } from "react";
import { AccountForm } from "@/components/account-form";

export default function AccountPage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-xl px-6 py-14 text-muted">Loading account…</div>}>
      <AccountForm />
    </Suspense>
  );
}
