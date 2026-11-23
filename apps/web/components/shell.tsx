import { cookies } from "next/headers";
import Link from "next/link";
import { ADMIN_COOKIE, isLocalDevAdmin } from "@/lib/api";

const NAV = [
  { href: "/data-products", label: "Data Products" },
  { href: "/explore", label: "Explore" },
  { href: "/developers", label: "Developers" },
  { href: "/docs", label: "Documentation" },
  { href: "/account", label: "Account" },
];

export async function Shell({ children }: { children: React.ReactNode }) {
  const isAdmin = Boolean(cookies().get(ADMIN_COOKIE)?.value) || isLocalDevAdmin();
  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-line bg-paper/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Link href="/" className="flex items-baseline gap-2">
            <span className="font-serif text-xl tracking-tight text-ink">Ask Bhalo</span>
            <span className="text-xs uppercase tracking-[0.18em] text-muted">Data products</span>
          </Link>
          <nav className="flex flex-wrap items-center justify-end gap-4 text-sm text-muted md:gap-7">
            {NAV.map((item) => (
              <Link key={item.href} href={item.href} className="hover:text-ink">
                {item.label}
              </Link>
            ))}
            {isAdmin ? (
              <Link href="/admin" className="font-medium text-teal hover:text-ink">
                Admin
              </Link>
            ) : null}
          </nav>
        </div>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-6 py-8 text-sm text-muted md:flex-row md:items-center md:justify-between">
          <p>Ask Bhalo — governed public data products for Canada.</p>
          <nav className="flex flex-wrap gap-4">
            <Link href="/data-products" className="hover:text-ink">
              Data Products
            </Link>
            <Link href="/developers" className="hover:text-ink">
              Developers
            </Link>
            <Link href="/docs" className="hover:text-ink">
              Documentation
            </Link>
            <Link href="/account" className="hover:text-ink">
              Account
            </Link>
            <Link href="/terms" className="hover:text-ink">
              Terms
            </Link>
            <Link href="/privacy" className="hover:text-ink">
              Privacy
            </Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}
