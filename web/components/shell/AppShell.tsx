"use client";

import * as React from "react";
import { usePathname } from "next/navigation";
import { Menu, OctagonX } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { IS_SAMPLE_MODE } from "@/lib/api";
import { useMe, useMeta, useResumeAll } from "@/lib/queries";
import { cn } from "@/lib/cn";
import { AppSidebar } from "./AppSidebar";
import { CommandBar } from "./CommandBar";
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

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const [collapsed, toggle] = useCollapsed();
  const [menuOpen, setMenuOpen] = React.useState(false);
  const { data: meta } = useMeta();
  const { data: user } = useMe();
  const resumeAll = useResumeAll();
  const isAdmin = user?.role === "admin";

  React.useEffect(() => setMenuOpen(false), [pathname]);

  // The home page brings its own header and footer.
  if (pathname === "/") return children;

  const mode = IS_SAMPLE_MODE ? "Sample data" : meta?.mode_label;
  return (
    <div className={cn("shell", collapsed && "is-collapsed")}>
      <a href="#main-content" className="skip-link">Skip to the page</a>
      <AppSidebar collapsed={collapsed} onCollapse={toggle} open={menuOpen} onOpenChange={setMenuOpen} />
      <div className="shell-page">
        <header className="bar">
          <button type="button" className="icon-button bar-menu" aria-label="Open the menu" onClick={() => setMenuOpen(true)}><Menu aria-hidden="true" /></button>
          <span className="bar-mode">{mode ? <span data-live={meta?.mode === "live" && !IS_SAMPLE_MODE ? "" : undefined}>{mode}</span> : null}</span>
          <CommandBar />
          <div className="bar-end">
            {isAdmin ? <StopAllControl stopped={Boolean(meta?.stopped)} /> : null}
            <NotificationsPopover enabled={Boolean(user)} />
          </div>
        </header>
        {meta?.stopped ? (
          <div role="status" className="stopped">
            <OctagonX aria-hidden="true" />
            <p>All work is stopped. New jobs and results are refused until an admin starts the network again.</p>
            {isAdmin ? <Button variant="secondary" size="sm" loading={resumeAll.isPending} onClick={() => resumeAll.mutate()}>Resume</Button> : null}
          </div>
        ) : null}
        <main id="main-content" className="shell-main">{children}</main>
      </div>
    </div>
  );
}
