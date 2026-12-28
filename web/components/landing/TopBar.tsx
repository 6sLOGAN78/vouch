"use client";

import * as React from "react";
import Link from "next/link";
import { JudgeButton } from "@/components/shell/GuestEntry";
import { Wordmark } from "@/components/shell/Wordmark";

const LINKS = [
  { href: "#how", label: "How it works" }, { href: "/agents/", label: "Agents" }, { href: "#apps", label: "Apps" }, { href: "#build", label: "Developers" }, { href: "#questions", label: "Questions" },
];

export function TopBar() {
  const [past, setPast] = React.useState(false);
  React.useEffect(() => {
    const look = () => setPast(scrollY > 24);
    look();
    addEventListener("scroll", look, { passive: true });
    return () => removeEventListener("scroll", look);
  }, []);
  return (
    <header className="top" data-past={past || undefined}>
      <Link href="/" className="top-logo" aria-label="Vouch, home"><span aria-hidden="true"><Wordmark /></span></Link>
      <nav aria-label="Main navigation" className="top-links">{LINKS.map((l) => <Link key={l.href} href={l.href}>{l.label}</Link>)}</nav>
      <Link href="/jobs/" className="button button-plain top-open">Open Vouch</Link>
      <JudgeButton className="button button-quiet">For the hackathon</JudgeButton>
    </header>
  );
}
