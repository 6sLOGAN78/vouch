"use client";

import * as React from "react";
import { usePathname } from "next/navigation";
import { Menu, OctagonX } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { useMe, useMeta, useResumeAll } from "@/lib/queries";
import { cn } from "@/lib/cn";
import { AppSidebar } from "./AppSidebar";
import { CommandBar } from "./CommandBar";
import { Crumbs } from "./Crumbs";
import { NotificationsPopover } from "./NotificationsPopover";
import { StopAllControl } from "./StopAllControl";

const KEY = "vouch-sidebar";

/** Remembers on this computer whether the sidebar is closed. Ctrl B changes it. */
function useCollapsed(): [boolean, () => void] {
  const [collapsed, setCollapsed] = React.useState(false);
  React.useEffect(() => {
    try { setCollapsed(localStorage.getItem(KEY) === "closed"); } catch { /* storage is blocked: it starts open */ }
  }, []);
  const toggle = React.useCallback(() => setCollapsed((now) => {
    try { localStorage.setItem(KEY, now ? "open" : "closed"); } catch { /* it lasts until the page closes */ }
    return !now;
  }), []);
  React.useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "b" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); toggle(); }
    };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  }, [toggle]);
  return [collapsed, toggle];
}

const never = () => () => {};
/** App pages depend on who is signed in, so they are drawn only in the browser. The built HTML holds the frame alone. */
const useInBrowser = () => React.useSyncExternalStore(never, () => true, () => false);

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const [collapsed, toggle] = useCollapsed();
  const [menuOpen, setMenuOpen] = React.useState(false);
  const page = React.useRef<HTMLElement>(null);
  const ready = useInBrowser();
  const { data: meta } = useMeta();
  const { data: user } = useMe();
  const resumeAll = useResumeAll();
  const isAdmin = user?.role === "admin";

  // The page scrolls inside its panel, so a new page has to be put back to its top by hand.
  React.useEffect(() => { setMenuOpen(false); page.current?.scrollTo(0, 0); }, [pathname]);

  // The home page brings its own header and footer.
  if (pathname === "/") return children;

  return (
    <div className={cn("shell", collapsed && "is-collapsed")}>
      <a href="#main-content" className="skip-link">Skip to the page</a>
      <AppSidebar collapsed={collapsed} onCollapse={toggle} open={menuOpen} onOpenChange={setMenuOpen} />
      <div className="shell-page">
        <header className="bar">
          <button type="button" className="icon-button bar-menu" aria-label="Open the menu" onClick={() => setMenuOpen(true)}><Menu aria-hidden="true" /></button>
          <Crumbs />
          <CommandBar />
          <div className="bar-end">
            {meta ? <span className="bar-mode" data-live={meta.mode === "live" ? "" : undefined}>{meta.mode_label}</span> : null}
            {user ? <StopAllControl admin={isAdmin} stopped={Boolean(isAdmin ? meta?.stopped : meta?.stopped_by_you)} /> : null}
            <NotificationsPopover enabled={Boolean(user)} />
          </div>
        </header>
        {meta?.stopped || meta?.stopped_by_you ? (
          <div role="status" className="stopped">
            <OctagonX aria-hidden="true" />
            <p>{meta.stopped ? "All work is stopped. New jobs and results are refused until an admin starts the network again." : "You stopped all your work. Nothing new starts for you until you press Resume."}</p>
            {isAdmin || !meta.stopped ? <Button variant="secondary" size="sm" loading={resumeAll.isPending} onClick={() => resumeAll.mutate()}>Resume</Button> : null}
          </div>
        ) : null}
        <main ref={page} id="main-content" tabIndex={0} className="shell-main">{ready ? children : null}</main>
      </div>
    </div>
  );
}
