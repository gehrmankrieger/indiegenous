import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/Loading";

import { SitePageView } from "@/components/SitePageView";

export const metadata: Metadata = { title: "Writer rules" };

export default function RulesPage() {
  return (
    <Suspense fallback={<Loading />}>
      <SitePageView slug="rules" fallbackTitle="Writer rules" />
    </Suspense>
  );
}
