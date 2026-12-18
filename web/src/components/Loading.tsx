/** A placeholder for data from the API. If loading takes more than a few seconds (the API
 * starting up after a quiet spell), a line says why. CSS only: no client code. */
export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div role="status" className="space-y-6">
      <div className="h-64 animate-pulse rounded-2xl bg-surface" />
      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {[0, 1, 2].map((i) => (
          <div key={i} className="h-56 animate-pulse rounded-xl bg-surface" />
        ))}
      </div>
      <p className="text-sm text-muted">{label}</p>
      <p className="appear-late text-sm text-muted">
        The server sleeps when the site is quiet; the first visit can take up to a minute.
      </p>
    </div>
  );
}

export function SectionHead({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="mb-5 flex items-end justify-between gap-4 border-b border-line pb-3">
      <h2 className="section-title">
        <span className="mr-2 inline-block h-5 w-1.5 -translate-y-0.5 rounded-sm bg-accent-strong align-middle" />
        {title}
      </h2>
      {children}
    </div>
  );
}
