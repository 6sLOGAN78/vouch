"use client";

// Structure adapted from shadcn/ui's "sidebar-07" block (MIT), rebuilt on Base UI. See THIRD_PARTY.md.
import * as React from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Dialog as Sheet } from "@base-ui/react/dialog";
import { Activity, Blocks, PanelLeft, Plus, SquarePen, Swords, Users, X } from "lucide-react";
import { describeJobState, groupByDay, isJobUnfinished } from "@/lib/format";
import { useJobs, useMe, useMeta } from "@/lib/queries";
import { Skeleton } from "@/components/ui/Skeleton";
import { cn } from "@/lib/cn";
import type { JobSummary } from "@/lib/types";
import { AccountMenu } from "./AccountMenu";
import { Wordmark } from "./Wordmark";

const PLACES = [
  { href: "/agents/", label: "Agents", Icon: Users, also: "/agent" },
  { href: "/attacks/", label: "Attack arena", Icon: Swords, also: null },
  { href: "/apps/", label: "Connected apps", Icon: Blocks, also: null },
];

function JobLine({ job, here }: { job: JobSummary; here: boolean }) {
  const state = describeJobState(job.state);
  const running = isJobUnfinished(job.state) && job.state !== "AWAITING_HUMAN";
  return (
    <li>
      <Link href={`/job/?id=${encodeURIComponent(job.id)}`} aria-current={here ? "page" : undefined} className="side-link side-job">
        <span className="truncate">{job.title}</span>
        {job.needs_you ? <b className="side-badge">Needs you</b> : running ? <i className="side-running" title={state.label} /> : null}
        <span className="sr-only">{job.needs_you ? "" : state.label}</span>
      </Link>
    </li>
  );
}

function History() {
  const id = useSearchParams().get("id");
  const pathname = usePathname() ?? "";
  const { data: user, isLoading: findingOut } = useMe();
  const { data, isLoading } = useJobs(Boolean(user));
  if (findingOut || isLoading) {
    return <div className="grid gap-3 px-3 py-2" aria-hidden="true">{[82, 64, 74, 50].map((w) => <Skeleton key={w} className="h-4" style={{ width: `${w}%` }} />)}</div>;
  }
  const jobs = data?.jobs ?? [];
  if (jobs.length === 0) return <p className="px-3 py-1 type-small text-ink-soft">{user ? "Your jobs will be listed here." : "Sign in to see your jobs."}</p>;
  return groupByDay(jobs).map(([day, list]) => (
    <section key={day} aria-label={day}>
      <h3 className="side-heading">{day}</h3>
      <ul>{list.map((j) => <JobLine key={j.id} job={j} here={pathname.startsWith("/job/") && id === j.id} />)}</ul>
    </section>
  ));
}

function SideContent({ onToggle, toggleLabel, closing }: { onToggle: () => void; toggleLabel: string; closing?: boolean }) {
  const pathname = usePathname() ?? "/";
  const { data: meta } = useMeta();
  const { data: user } = useMe();
  const places = user?.role === "admin" ? [...PLACES, { href: "/monitoring/", label: "Monitoring", Icon: Activity, also: null }] : PLACES;
  return (
    <>
      <div className="side-top">
        <Link href="/" className="side-logo" aria-label="Vouch, home"><Wordmark /></Link>
        <button type="button" onClick={onToggle} aria-label={toggleLabel} title={closing ? undefined : `${toggleLabel} (Ctrl B)`} className="icon-button">
          {closing ? <X aria-hidden="true" /> : <PanelLeft aria-hidden="true" />}
        </button>
      </div>
      <nav aria-label="Main navigation" className="side-nav">
        <Link href="/jobs/" className="side-link side-new" title="New job"><SquarePen aria-hidden="true" /><span>New job</span></Link>
        {places.map(({ href, label, Icon, also }) => {
          const here = pathname.startsWith(href) || (also !== null && pathname.startsWith(`${also}/`));
          return (
            <Link key={href} href={href} title={label} aria-current={here ? "page" : undefined} className="side-link">
              <Icon aria-hidden="true" /><span>{label}</span>
            </Link>
          );
        })}
      </nav>
      <div className="side-history"><React.Suspense fallback={null}><History /></React.Suspense></div>
      <div className="side-bottom">
        <Link href="/agents/?add=1" className="side-link side-list" title="List your agent"><Plus aria-hidden="true" /><span>List your agent</span></Link>
        <div className="side-me"><AccountMenu user={user} meta={meta} /></div>
      </div>
    </>
  );
}

/** On a computer the bar stays beside the page. On a phone it slides over it. */
export function AppSidebar({ collapsed, onCollapse, open, onOpenChange }: {
  collapsed: boolean; onCollapse: () => void; open: boolean; onOpenChange: (open: boolean) => void;
}) {
  return (
    <>
      <aside className={cn("side", collapsed && "is-collapsed")} aria-label="Sidebar">
        <SideContent onToggle={onCollapse} toggleLabel={collapsed ? "Open the sidebar" : "Close the sidebar"} />
      </aside>
      <Sheet.Root open={open} onOpenChange={onOpenChange}>
        <Sheet.Portal>
          <Sheet.Backdrop className="vouch-backdrop fixed inset-0 z-50 bg-black/45" />
          <Sheet.Popup className="side side-sheet">
            <Sheet.Title className="sr-only">Menu</Sheet.Title>
            <SideContent onToggle={() => onOpenChange(false)} toggleLabel="Close the menu" closing />
          </Sheet.Popup>
        </Sheet.Portal>
      </Sheet.Root>
    </>
  );
}
