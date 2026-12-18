import Link from "next/link";

export default function NotFound() {
  return (
    <section className="mx-auto max-w-xl py-16 text-center">
      <p className="kicker">404</p>
      <h1 className="mt-2 font-display text-6xl font-extrabold uppercase tracking-tight">Not found</h1>
      <p className="mt-3 text-muted">This page doesn&apos;t exist, or it was deleted.</p>
      <div className="mt-8 flex justify-center gap-3">
        <Link href="/" className="btn btn-primary">
          Front page
        </Link>
        <Link href="/games" className="btn btn-ghost">
          Games
        </Link>
      </div>
    </section>
  );
}
