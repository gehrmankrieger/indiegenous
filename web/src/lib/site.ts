export const SITE_NAME = process.env.NEXT_PUBLIC_SITE_NAME ?? "Indiegenous";

export function day(iso: string | null | undefined): string {
  return iso ? new Date(iso).toISOString().slice(0, 10) : "";
}

export const KIND_LABELS = {
  review: "Review",
  patch: "Patch take",
  news: "News",
  opinion: "Opinion",
} as const;

export const VERDICT_LABELS = { buy: "Buy", wait: "Wait for a sale", skip: "Skip" } as const;
