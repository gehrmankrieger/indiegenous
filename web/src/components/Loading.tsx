/** A loading line for data from the API. If loading takes more than a few seconds (the API
 * starting up after a quiet spell), a second line says why. CSS only: no client code. */
export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="opacity-60" role="status">
      <p>{label}</p>
      <p className="appear-late mt-1 text-sm">
        The server sleeps when the site is quiet; the first visit can take up to a minute.
      </p>
    </div>
  );
}
