"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export const NAV = [
  { href: "/", label: "Feed" },
  { href: "/games", label: "Games" },
  { href: "/rules", label: "Rules" },
  { href: "/about", label: "About" },
] as const;

const link = "font-display text-[0.95rem] font-semibold uppercase tracking-[0.08em] transition-colors";

function isActive(path: string, href: string): boolean {
  if (href === "/") return path === "/" || path.startsWith("/pieces");
  return path.startsWith(href);
}

/** The main links, with the current section marked. */
export function NavLinks({ className = "" }: { className?: string }) {
  const path = usePathname();
  return (
    <nav className={className}>
      {NAV.map(({ href, label }) => {
        const active = isActive(path, href);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={`${link} ${active ? "text-fg underline decoration-accent decoration-2 underline-offset-[10px]" : "text-muted hover:text-fg"}`}
          >
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

/** The same links without the current-section mark (shown while the page loads). */
export function PlainNavLinks({ className = "" }: { className?: string }) {
  return (
    <nav className={className}>
      {NAV.map(({ href, label }) => (
        <Link key={href} href={href} className={`${link} text-muted hover:text-fg`}>
          {label}
        </Link>
      ))}
    </nav>
  );
}
