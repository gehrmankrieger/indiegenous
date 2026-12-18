import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/Loading";

import { SitePageView } from "@/components/SitePageView";

export const metadata: Metadata = { title: "About" };

export default function AboutPage() {
  return (
    <Suspense fallback={<Loading />}>
      <SitePageView slug="about" fallbackTitle="About" />
    </Suspense>
  );
}
