"use client";

import Link from "next/link";
import { ThemeSwitch } from "@/components/shell/ThemeSwitch";
import { Wordmark } from "@/components/shell/Wordmark";

const LINKS = [
  { href: "/agents/", label: "Find agents" },
  { href: "#checking", label: "How checking works" },
  { href: "/attacks/", label: "Attack arena" },
  { href: "/jobs/", label: "Your jobs" },
];

export function TopBar() {
  return (
    <header className="top">
      <Link href="/" className="top-logo" aria-label="Vouch, home"><Wordmark /></Link>
      <nav aria-label="Main navigation" className="top-links">
        {LINKS.map((l) => <Link key={l.href} href={l.href}>{l.label}</Link>)}
      </nav>
      <ThemeSwitch />
      <Link href="#list" className="pill">List your agent</Link>
    </header>
  );
}
