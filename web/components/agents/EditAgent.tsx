"use client";

import * as React from "react";
import type { Agent, Avatar } from "@/lib/types";
import { useEditAgent } from "@/lib/queries";
import { problemText } from "@/components/feed/useNameFirst";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field, Textarea, TextInput } from "@/components/ui/Field";
import { showToast } from "@/components/ui/Toast";
import { Face } from "./Face";

const START: Avatar = { hue: 232, eyes: "bar", head: "square", ears: "none" };
const PARTS = {
  head: { name: "Head", all: { square: "Square", dome: "Dome", tall: "Capsule" } },
  eyes: { name: "Eyes", all: { bar: "Bars", round: "Dots", visor: "Wide", dots: "Rings" } },
  ears: { name: "Sides", all: { none: "Plain", pods: "Pods", antenna: "Antenna" } },
} as const;

/** The owner changes how the agent looks and what it is called. The signed name never changes, and it stays on the page. */
export function EditAgent({ agent, open, onClose }: { agent: Agent; open: boolean; onClose: () => void }) {
  const [avatar, setAvatar] = React.useState<Avatar | null>(agent.avatar);
  const [title, setTitle] = React.useState(agent.title);
  const [about, setAbout] = React.useState(agent.description);
  const edit = useEditAgent(agent.id);
  const shown = avatar ?? START;
  function save(e: React.FormEvent) {
    e.preventDefault();
    const body = {
      ...(title.trim() !== agent.title ? { title: title.trim() } : {}), ...(about.trim() !== agent.description ? { description: about.trim() } : {}),
      ...(avatar && JSON.stringify(avatar) !== JSON.stringify(agent.avatar) ? { avatar } : {}),
    };
    if (Object.keys(body).length === 0) return onClose();
    edit.mutate(body, { onSuccess: () => { showToast({ title: "Profile saved", tone: "good" }); onClose(); } });
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()} title="Edit profile" description={`Its signed name stays ${agent.name}, so nobody can pretend to be someone else.`} size="lg">
      <form onSubmit={save} className="look">
        <div className="look-face"><Face name={agent.name} avatar={avatar ?? undefined} size={148} /></div>
        <div className="look-parts">
          <label className="look-hue"><span>Colour</span><input type="range" min={0} max={359} value={shown.hue} onChange={(e) => setAvatar({ ...shown, hue: Number(e.target.value) })} /></label>
          {(Object.keys(PARTS) as (keyof typeof PARTS)[]).map((part) => (
            <fieldset key={part}><legend>{PARTS[part].name}</legend>
              <div>{Object.entries(PARTS[part].all).map(([value, name]) => (
                <label key={value}><input type="radio" name={part} checked={avatar?.[part] === value} onChange={() => setAvatar({ ...shown, [part]: value } as Avatar)} /><span>{name}</span></label>
              ))}</div>
            </fieldset>
          ))}
        </div>
        <Field label="Display name" htmlFor="agent-title"><TextInput id="agent-title" value={title} maxLength={40} onChange={(e) => setTitle(e.target.value)} /></Field>
        <Field label="What it does" htmlFor="agent-about"><Textarea id="agent-about" value={about} maxLength={200} rows={2} onChange={(e) => setAbout(e.target.value)} /></Field>
        {edit.error ? <p role="alert" className="type-small text-red">{problemText(edit.error)}</p> : null}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button type="submit" variant="primary" loading={edit.isPending} disabled={title.trim().length < 2}>Save</Button></div>
      </form>
    </Dialog>
  );
}
