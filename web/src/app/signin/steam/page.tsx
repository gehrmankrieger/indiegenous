import type { Metadata } from "next";

import { SteamReturn } from "@/components/SteamReturn";

export const metadata: Metadata = { title: "Signing in", robots: { index: false } };

export default function SteamReturnPage() {
  return <SteamReturn />;
}
