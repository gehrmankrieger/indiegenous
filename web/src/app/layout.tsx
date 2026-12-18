import type { Metadata } from "next";
import { Barlow_Condensed, Geist } from "next/font/google";
import Link from "next/link";
import { Suspense } from "react";

import { NavLinks, PlainNavLinks } from "@/components/NavLinks";
import { UserMenu } from "@/components/UserMenu";
import { SITE_NAME } from "@/lib/site";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const display = Barlow_Condensed({
  variable: "--font-display-face",
  subsets: ["latin"],
  weight: ["600", "700", "800"],
});

export const metadata: Metadata = {
  title: { default: SITE_NAME, template: `%s · ${SITE_NAME}` },
  description: "Game coverage written by players, with fact notes and disclosures.",
};

function Wordmark() {
  return (
    <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label={`${SITE_NAME}, front page`}>
      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent-strong">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="white" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M5 12.5l4.5 4.5L19 7.5" />
        </svg>
      </span>
      <span className="font-display text-xl font-extrabold uppercase tracking-wide sm:text-2xl">{SITE_NAME}</span>
    </Link>
  );
}

function FooterLinks({ title, links }: { title: string; links: [string, string][] }) {
  return (
    <div>
      <h2 className="kicker mb-3 text-muted">{title}</h2>
      <ul className="space-y-2 text-sm">
        {links.map(([href, label]) => (
          <li key={href}>
            <Link href={href} className="text-fg/80 hover:text-accent">
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function RootLayout({ children }: LayoutProps<"/">) {
  const desktopNav = "hidden items-center gap-6 md:flex";
  const mobileNav = "flex gap-6 overflow-x-auto px-4 pb-3 md:hidden";
  return (
    <html lang="en" className={`dark ${geistSans.variable} ${display.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <header className="sticky top-0 z-40 border-b border-line bg-bg/85 backdrop-blur-md">
          <div className="mx-auto flex h-16 max-w-6xl items-center gap-4 px-4 md:gap-8">
            <Wordmark />
            <Suspense fallback={<PlainNavLinks className={desktopNav} />}>
              <NavLinks className={desktopNav} />
            </Suspense>
            <div className="ml-auto flex items-center gap-2 sm:gap-4">
              <Link href="/write" className="btn btn-primary">
                Write
              </Link>
              <Suspense fallback={<span className="h-8 w-20 animate-pulse rounded-lg bg-surface" />}>
                <UserMenu />
              </Suspense>
            </div>
          </div>
          <Suspense fallback={<PlainNavLinks className={mobileNav} />}>
            <NavLinks className={mobileNav} />
          </Suspense>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">{children}</main>

        <footer className="mt-20 border-t border-line bg-surface">
          <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:grid-cols-2 md:grid-cols-[2fr_1fr_1fr]">
            <div className="space-y-4">
              <Wordmark />
              <p className="max-w-sm text-sm leading-relaxed text-muted">
                Game coverage written by players. Every published piece gets fact notes that cite
                their sources, and every writer answers the same disclosure questions.
              </p>
            </div>
            <FooterLinks title="Read" links={[["/", "Feed"], ["/games", "Games"], ["/about", "About"]]} />
            <FooterLinks title="Write" links={[["/write", "Write a piece"], ["/rules", "Writer rules"], ["/privacy", "Privacy"]]} />
          </div>
          <div className="border-t border-line">
            <div className="mx-auto max-w-6xl space-y-1 px-4 py-5 text-xs text-muted">
              <p>
                Fact notes are written by AI from cited sources and can be wrong or out of date:
                each one links its source.
              </p>
              <p>
                Sign-in and game data come from Steam. This site is not affiliated with Valve or
                Steam.
              </p>
            </div>
          </div>
        </footer>
      </body>
    </html>
  );
}
