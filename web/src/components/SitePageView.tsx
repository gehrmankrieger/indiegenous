import ReactMarkdown from "react-markdown";

import { api, ApiError, type SitePage } from "@/lib/api";
import { day } from "@/lib/site";

/** A text page kept in the database (no raw HTML is rendered from it). */
export async function SitePageView({ slug, fallbackTitle }: { slug: string; fallbackTitle: string }) {
  let page: SitePage | null = null;
  try {
    page = await api<SitePage>(`/pages/${slug}`);
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 404)) throw err;
  }
  return (
    <article className="mx-auto max-w-3xl">
      <header className="mb-8 border-b border-line pb-6">
        <h1 className="font-display text-5xl font-extrabold uppercase tracking-tight md:text-6xl">
          {page?.title ?? fallbackTitle}
        </h1>
        {page && <p className="mt-2 text-sm text-muted">Updated {day(page.updated_at)}</p>}
      </header>
      {page ? (
        <div className="prose-site">
          <ReactMarkdown>{page.markdown}</ReactMarkdown>
        </div>
      ) : (
        <p className="text-muted">Not written yet.</p>
      )}
    </article>
  );
}
