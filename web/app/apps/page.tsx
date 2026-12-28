"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Ban, Eye, PenLine } from "lucide-react";
import { AgentName } from "@/components/agents/AgentName";
import { problemText } from "@/components/feed/useNameFirst";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Empty } from "@/components/ui/Empty";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import { Switch } from "@/components/ui/Switch";
import { showToast } from "@/components/ui/Toast";
import { AppTile } from "@/lib/apps";
import { formatRelativeTime } from "@/lib/format";
import { useConnectionControl, useConnections, useMe } from "@/lib/queries";
import type { ConnectedApp } from "@/lib/types";

const plain = (name: string) => name.replace(/ \(sandbox\)$/, "");

/** Who gets access, to what, and what stays impossible. Nothing is turned on by itself except looking. */
function Access({ app, onClose }: { app: ConnectedApp; onClose: () => void }) {
  const control = useConnectionControl();
  const [chosen, setChosen] = React.useState(() => new Set(app.scopes.filter((s) => (app.connected ? s.granted : s.kind === "read")).map((s) => s.id)));
  const name = plain(app.name);
  const flip = (id: string) => setChosen((now) => { const next = new Set(now); if (!next.delete(id)) next.add(id); return next; });
  const save = (e: React.FormEvent) => {
    e.preventDefault();
    control.mutate({ app: app.app, action: "connect", scopes: [...chosen] }, { onSuccess: () => { showToast({ title: `${name} connected`, description: "Agents still ask you in every job.", tone: "good" }); onClose(); } });
  };
  const leave = () => control.mutate({ app: app.app, action: "disconnect" }, { onSuccess: () => { showToast({ title: `${name} disconnected`, tone: "neutral" }); onClose(); } });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={app.connected ? name : `Connect ${name}`} description="This is a practice version with made-up data. It never reaches the real app.">
      <form onSubmit={save} className="access">
        <h3>An agent may ask to</h3>
        {app.scopes.map((s) => <Switch key={s.id} checked={chosen.has(s.id)} onCheckedChange={() => flip(s.id)} label={s.label} description={s.kind === "read" ? "Looking only" : "You approve the exact change first"} />)}
        <h3>No agent can ever</h3>
        <p className="access-never"><Ban aria-hidden="true" />{app.never.join(", ").toLowerCase().replace(/^./, (l) => l.toUpperCase())}</p>
        <p className="access-note">Only the agent you allow sees the answer, and only until its job ends.</p>
        {app.used_by.length ? <><h3>Used by</h3><ul className="access-used">{app.used_by.slice(0, 5).map((u, i) => <li key={i}><b><AgentName name={u.agent} /></b> {u.action.replace(/_/g, " ")}<time>{formatRelativeTime(u.ts)}</time></li>)}</ul></> : null}
        {control.error ? <p role="alert" className="type-small text-red">{problemText(control.error)}</p> : null}
        <div className="access-end">{app.connected ? <Button variant="danger-subtle" onClick={leave} loading={control.isPending && control.variables.action === "disconnect"}>Disconnect</Button> : <Button variant="ghost" onClick={onClose}>Cancel</Button>}
          <Button type="submit" variant="primary" disabled={chosen.size === 0} loading={control.isPending && control.variables.action === "connect"}>{app.connected ? "Save" : "Connect"}</Button></div>
      </form>
    </Dialog>
  );
}

export default function AppsScreen() {
  const router = useRouter();
  const { data: user, isLoading: findingOut } = useMe();
  const { data, error, refetch } = useConnections(Boolean(user));
  const [open, setOpen] = React.useState<string | null>(null);
  const apps = data?.apps ?? [];
  const chosen = apps.find((a) => a.app === open);
  const kinds = [...new Set(apps.map((a) => a.category))];
  return (
    <div className="wide">
      <header className="page-top"><h1>Connected apps</h1><p>Practice versions with made-up data. An agent asks you before each use.</p></header>
      {!user && !findingOut ? <Empty title="Sign in to connect an app" description="Your connections belong to your account." action={<Button variant="primary" onClick={() => router.push("/signin/")}>Sign in</Button>} />
        : error ? <ErrorPanel error={error} onRetry={() => void refetch()} />
        : !data ? <div className="grid gap-4" aria-hidden="true">{[0, 1, 2, 3].map((n) => <Skeleton key={n} className="h-14 w-full" />)}</div> : null}
      {kinds.map((kind) => (
        <section key={kind} aria-labelledby={`apps-${kind}`}><h2 id={`apps-${kind}`} className="group-name">{kind}</h2>
          <ul className="app-cards">{apps.filter((a) => a.category === kind).map((a) => (
            <li key={a.app}><button type="button" onClick={() => setOpen(a.app)} aria-label={`${plain(a.name)}, ${a.connected ? "connected" : "not connected"}`}>
              <span className="app-top"><AppTile app={a.app} /><b>{plain(a.name)}</b><em data-on={a.connected || undefined}>{a.connected ? "Connected" : "Connect"}</em></span>
              <span className="app-about">{a.description}</span>
              <span className="app-can"><span><Eye aria-hidden="true" />{a.scopes.some((s) => s.kind === "read") ? "Looks" : "Cannot look"}</span>{a.scopes.some((s) => s.kind === "change") ? <span><PenLine aria-hidden="true" />Prepares</span> : null}<span><Ban aria-hidden="true" />Never {a.never[0]?.toLowerCase()}</span></span>
            </button></li>
          ))}</ul></section>
      ))}
      {chosen ? <Access key={chosen.app} app={chosen} onClose={() => setOpen(null)} /> : null}
    </div>
  );
}
