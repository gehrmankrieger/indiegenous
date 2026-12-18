import type { Metadata } from "next";
import { Geist } from "next/font/google";
import Link from "next/link";
import { Suspense } from "react";

import { UserMenu } from "@/components/UserMenu";
import { SITE_NAME } from "@/lib/site";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: SITE_NAME, template: `%s · ${SITE_NAME}` },
  description: "Game coverage written by players, with fact notes and disclosures.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col">
        <header className="border-b border-black/10 dark:border-white/15">
          <nav className="mx-auto flex max-w-3xl flex-wrap items-center gap-x-5 gap-y-2 px-4 py-3">
            <Link href="/" className="text-lg font-bold">
              {SITE_NAME}
            </Link>
            <Link href="/">Feed</Link>
            <Link href="/games">Games</Link>
            <Link href="/write">Write</Link>
            <Link href="/rules">Rules</Link>
            <Link href="/about">About</Link>
            <span className="ml-auto">
              <Suspense fallback={<span className="text-sm opacity-60">…</span>}>
                <UserMenu />
              </Suspense>
            </span>
          </nav>
        </header>
        <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-6">{children}</main>
        <footer className="mx-auto w-full max-w-3xl space-y-1 px-4 py-6 text-sm opacity-70">
          <p>
            Fact notes are written by AI from cited sources and can be wrong or out of date:
            each one links its source.
          </p>
          <p>
            Sign-in and game data come from Steam. This site is not affiliated with Valve or
            Steam. <Link href="/privacy" className="underline">Privacy</Link>
          </p>
        </footer>
      </body>
    </html>
  );
}
