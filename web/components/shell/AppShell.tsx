"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  FlaskConical,
  Menu,
  OctagonX,
  Radio,
  ScanLine,
  X,
} from "lucide-react";
import { IS_SAMPLE_MODE } from "@/lib/api";
import { useMe, useMeta, useResumeAll } from "@/lib/queries";
import { cn } from "@/lib/cn";
import { Button } from "@/components/ui/Button";
import { NotificationsPopover } from "./NotificationsPopover";
import { AccountMenu } from "./AccountMenu";
import { StopAllControl } from "./StopAllControl";

const NAV_ITEMS = [
  { href: "/jobs/", label: "Your jobs", match: ["/jobs", "/job"] },
  { href: "/agents/", label: "Agents", match: ["/agents"] },
  { href: "/attacks/", label: "Attack arena", match: ["/attacks"] },
  { href: "/apps/", label: "Connected apps", match: ["/apps"] },
] as const;

function isNavActive(pathname: string, prefixes: readonly string[]): boolean {
  const clean = pathname.replace(/\/+$/, "") || "/";
  return prefixes.some((prefix) => clean === prefix || clean.startsWith(`${prefix}/`));
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);

  const { data: meta } = useMeta();
  const { data: user } = useMe();
  const resumeAll = useResumeAll();

  const isHome = pathname === "/" || pathname === "";
  const isAdmin = user?.role === "admin";
  const showStopAll = isAdmin && !isHome;
  const modeLabel = meta?.mode_label ?? (meta?.mode === "live" ? "Live AI" : "Recorded AI replies");

  React.useEffect(() => {
    setMobileMenuOpen(false);
  }, [pathname]);

  return (
    <div className="min-h-dvh flex flex-col bg-canvas text-ink">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[70] focus:rounded-[10px] focus:bg-metal focus:px-4 focus:py-2.5 focus:text-sm focus:font-medium focus:text-white"
      >
        Skip to main content
      </a>

      <header className="sticky top-0 z-40 border-b border-edge bg-surface/95 backdrop-blur-xs">
        <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between gap-3 px-4 sm:px-6">
          <div className="flex items-center gap-4 min-w-0">
            <Link
              href="/"
              className="inline-flex min-h-11 items-center gap-2 text-ink font-semibold text-[1.0625rem] tracking-[-0.02em] shrink-0"
            >
              <span
                className="relative flex h-8 w-8 items-center justify-center rounded-[7px] bg-metal-tint text-metal"
                aria-hidden="true"
              >
                <ScanLine className="h-4 w-4" />
              </span>
              <span>Vouch</span>
            </Link>

            <nav aria-label="Main navigation" className="hidden lg:flex items-center gap-0.5">
              {NAV_ITEMS.map((item) => {
                const active = isNavActive(pathname, item.match);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "inline-flex min-h-10 items-center rounded-[10px] px-2.5 text-sm font-medium transition-colors duration-150 whitespace-nowrap",
                      active
                        ? "bg-metal-tint text-metal"
                        : "text-ink-soft hover:bg-surface-subtle hover:text-ink"
                    )}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <div className="hidden md:flex items-center gap-2">
              {IS_SAMPLE_MODE ? (
                <span className="inline-flex items-center gap-1.5 rounded-[6px] border border-organic/30 bg-organic-tint px-2.5 py-1 type-caption font-medium text-organic-deep whitespace-nowrap">
                  <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  Sample data
                </span>
              ) : null}
              <span
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-[6px] border px-2.5 py-1 type-caption font-medium whitespace-nowrap",
                  meta?.mode === "live"
                    ? "border-green/30 bg-green-tint text-green"
                    : "border-edge bg-surface-subtle text-ink-soft"
                )}
              >
                <Radio className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                {modeLabel}
              </span>
            </div>

            {showStopAll ? (
              <div className="hidden sm:block">
                <StopAllControl stopped={Boolean(meta?.stopped)} />
              </div>
            ) : null}

            <NotificationsPopover enabled={Boolean(user)} />
            <AccountMenu user={user} meta={meta} />

            <button
              type="button"
              aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen((v) => !v)}
              className="vouch-pressable lg:hidden inline-flex h-11 w-11 items-center justify-center rounded-[10px] text-ink-soft hover:bg-surface-subtle hover:text-ink cursor-pointer"
            >
              {mobileMenuOpen ? (
                <X className="h-5 w-5" aria-hidden="true" />
              ) : (
                <Menu className="h-5 w-5" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>

        {/* Compact status strip for narrow screens so mode, sample label, and Stop all stay visible without horizontal overflow */}
        <div className="md:hidden border-t border-edge bg-canvas/90 px-4 py-2">
          <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {IS_SAMPLE_MODE ? (
                <span className="inline-flex items-center gap-1 rounded-[6px] border border-organic/30 bg-organic-tint px-2 py-0.5 type-caption font-medium text-organic-deep">
                  <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  Sample data
                </span>
              ) : null}
              <span className="inline-flex items-center gap-1 rounded-[6px] border border-edge bg-surface px-2 py-0.5 type-caption font-medium text-ink-soft">
                <Radio className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                {modeLabel}
              </span>
            </div>
            {showStopAll ? (
              <div className="sm:hidden">
                <StopAllControl stopped={Boolean(meta?.stopped)} />
              </div>
            ) : null}
          </div>
        </div>

        {/* Mobile navigation drawer */}
        {mobileMenuOpen ? (
          <nav
            aria-label="Mobile navigation"
            className="lg:hidden border-t border-edge bg-surface px-4 py-3"
          >
            <ul className="flex flex-col gap-1">
              {NAV_ITEMS.map((item) => {
                const active = isNavActive(pathname, item.match);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "flex min-h-11 items-center rounded-[10px] px-3 text-base font-medium",
                        active
                          ? "bg-metal-tint text-metal"
                          : "text-ink hover:bg-surface-subtle"
                      )}
                    >
                      {item.label}
                    </Link>
                  </li>
                );
              })}
              {isAdmin ? (
                <li>
                  <Link
                    href="/monitoring/"
                    aria-current={isNavActive(pathname, ["/monitoring"]) ? "page" : undefined}
                    className={cn(
                      "flex min-h-11 items-center rounded-[10px] px-3 text-base font-medium",
                      isNavActive(pathname, ["/monitoring"])
                        ? "bg-metal-tint text-metal"
                        : "text-ink hover:bg-surface-subtle"
                    )}
                  >
                    Monitoring
                  </Link>
                </li>
              ) : null}
            </ul>
          </nav>
        ) : null}
      </header>

      {meta?.stopped ? (
        <div
          role="status"
          className="border-b border-red/30 bg-red-tint px-4 py-3 text-ink"
        >
          <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-3 sm:px-2">
            <div className="flex items-center gap-2.5">
              <OctagonX className="h-4 w-4 shrink-0 text-red" aria-hidden="true" />
              <p className="type-small font-medium text-ink">
                All network work is stopped. New jobs and agent results are refused until resumed.
              </p>
            </div>
            {isAdmin ? (
              <Button
                variant="secondary"
                size="sm"
                loading={resumeAll.isPending}
                onClick={() => resumeAll.mutate()}
              >
                Resume network
              </Button>
            ) : null}
          </div>
        </div>
      ) : null}

      <main id="main-content" className="flex-1 w-full">
        {children}
      </main>
    </div>
  );
}
