import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/Loading";
import { SitePageView } from "@/components/SitePageView";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <Suspense fallback={<Loading />}>
      <SitePageView slug="privacy" fallbackTitle="Privacy" />
    </Suspense>
  );
}
