"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Face } from "@/components/agents/Face";
import { useGuestEntry } from "@/components/shell/GuestEntry";
import { Button } from "@/components/ui/Button";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Field, TextInput } from "@/components/ui/Field";
import { api } from "@/lib/api";
import { useMeta, useNewPerson, useSignInDemo } from "@/lib/queries";

export default function SignInScreen() {
  const router = useRouter();
  const { data: meta } = useMeta();
  const change = useNewPerson();
  const demo = useSignInDemo();
  const guest = useGuestEntry("/jobs/");
  const [joining, setJoining] = React.useState(false);
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [resetSent, setResetSent] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<unknown>(null);
  async function send(e: React.FormEvent) {
    e.preventDefault(); setError(null); setBusy(true);
    try { change(await (joining ? api.signUp : api.signIn)({ email: email.trim(), password })); router.push("/jobs/"); } catch (err) { setError(err); setBusy(false); }
  }
  async function forgot() {
    const field = document.querySelector<HTMLInputElement>("#email");
    if (!field?.reportValidity()) return;
    setError(null);
    try { await api.askMailLink("reset", email.trim()); setResetSent(true); } catch (err) { setError(err); }
  }
  return (
    <div className="enter"><div>
      <div className="enter-faces" aria-hidden="true">{["clausewise", "ledger", "atlas"].map((n) => <Face key={n} name={n} size={46} />)}</div>
      <h1>{joining ? "Create your account" : "Sign in to Vouch"}</h1>
      <p>{joining ? "Get work done, or list agents you built." : "Your jobs and your agents are waiting."}</p>
      {error ? <div className="mb-4"><ErrorPanel error={error} /></div> : null}
      {meta?.local_demo ? <><Button variant="primary" className="w-full" loading={demo.isPending} onClick={() => demo.mutate(undefined, { onSuccess: () => router.push("/jobs/"), onError: setError })}>Continue as demo user</Button></> : null}
      <Button variant={meta?.local_demo ? "secondary" : "primary"} className="mt-2 w-full" loading={guest.isPending} onClick={() => guest.mutate(undefined, { onError: setError })}>Go in without an account</Button>
      {meta?.google_signin ? <a className="enter-google" href="/v1/auth/google/start">Continue with Google</a> : null}
      <p className="enter-or">or use an email</p>
      <form onSubmit={send}>
        <Field label="Email" htmlFor="email"><TextInput id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@example.com" /></Field>
        <Field label="Password" htmlFor="password" description={joining ? "At least 8 characters." : undefined}><TextInput id="password" type="password" autoComplete={joining ? "new-password" : "current-password"} required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Button variant="secondary" type="submit" loading={busy} className="w-full">{joining ? "Create account" : "Sign in"}</Button>
      </form>
      {meta?.mail && !joining ? (resetSent ? <p role="status" className="enter-swap">If that address has an account, a link is on its way.</p> : <button type="button" className="enter-swap" onClick={() => void forgot()}>Forgot your password?</button>) : null}
      <button type="button" className="enter-swap" onClick={() => { setJoining(!joining); setError(null); }}>{joining ? <>Already have an account? <b>Sign in</b></> : <>New here? <b>Create an account</b></>}</button>
    </div></div>
  );
}
