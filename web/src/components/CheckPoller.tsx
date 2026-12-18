"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** While a piece's fact check is running, refresh the page every 5 s, for up to 3 minutes. */
export function CheckPoller() {
  const router = useRouter();
  useEffect(() => {
    let ticks = 0;
    const timer = setInterval(() => {
      ticks += 1;
      if (ticks > 36) clearInterval(timer);
      else router.refresh();
    }, 5000);
    return () => clearInterval(timer);
  }, [router]);
  return null;
}
