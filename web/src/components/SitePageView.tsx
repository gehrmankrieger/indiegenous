import ReactMarkdown from "react-markdown";

import { api, ApiError, type SitePage } from "@/lib/api";

/** A text page kept in the database (no raw HTML is rendered from it). */
export async function SitePageView({ slug, fallbackTitle }: { slug: string; fallbackTitle: string }) {
  let page: SitePage | null = null;
  try {
    page = await api<SitePage>(`/pages/${slug}`);
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 404)) throw err;
  }
  return (
    <article className="prose-sm">
      <h1 className="mb-4 text-2xl font-bold">{page?.title ?? fallbackTitle}</h1>
      {page ? (
        <div className="space-y-3 [&_a]:underline [&_h2]:mt-6 [&_h2]:text-lg [&_h2]:font-semibold [&_li]:ml-5 [&_ol]:list-decimal [&_ul]:list-disc">
          <ReactMarkdown>{page.markdown}</ReactMarkdown>
        </div>
      ) : (
        <p className="opacity-70">Not written yet.</p>
      )}
    </article>
  );
}
