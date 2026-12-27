"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/Button";
import { Field, TextInput } from "@/components/ui/Field";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { showToast } from "@/components/ui/Toast";
import { api, isApiError } from "@/lib/api";
import { queryKeys, useMeta, useSignInDemo } from "@/lib/queries";
import { useQueryClient } from "@tanstack/react-query";

export default function SignInPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const { data: meta } = useMeta();
  const signInDemo = useSignInDemo();

  const [mode, setMode] = React.useState<"signin" | "signup">("signin");
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<unknown>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const user =
        mode === "signin"
          ? await api.signIn({ email: email.trim(), password })
          : await api.signUp({ email: email.trim(), password });
      qc.setQueryData(queryKeys.me, user);
      showToast({ title: mode === "signin" ? "Signed in" : "Account created", tone: "good" });
      router.push("/jobs/");
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-[480px] px-4 sm:px-6 py-10">
      <div className="rounded-xl border border-edge bg-surface p-6 sm:p-8 space-y-6">
        <div>
          <h1 className="type-page-title text-ink">
            {mode === "signin" ? "Sign in" : "Create account"}
          </h1>
          <p className="type-small text-ink-soft mt-2">
            One account lets you request trips, connect sandbox apps, and register agents. Use made-up details only.
          </p>
        </div>

        {error ? <ErrorPanel error={error} /> : null}

        <form onSubmit={handleSubmit} className="space-y-4">
          <Field label="Email" htmlFor="auth-email" required>
            <TextInput
              id="auth-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@example.com"
            />
          </Field>

          <Field label="Password" htmlFor="auth-password" required>
            <TextInput
              id="auth-password"
              type="password"
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>

          <Button variant="primary" type="submit" loading={submitting} className="w-full">
            {mode === "signin" ? "Sign in" : "Create account"}
          </Button>
        </form>

        {meta?.local_demo ? (
          <div className="pt-4 border-t border-edge space-y-2.5">
            <Button
              variant="secondary"
              loading={signInDemo.isPending}
              className="w-full"
              onClick={() =>
                signInDemo.mutate(undefined, {
                  onSuccess: () => {
                    showToast({ title: "Signed in as demo user", tone: "good" });
                    router.push("/jobs/");
                  },
                  onError: (err) => {
                    if (isApiError(err)) setError(err);
                  },
                })
              }
            >
              Continue as demo user
            </Button>
            <p className="type-caption text-ink-soft">
              Available in the local demo only. No password is stored in the submission.
            </p>
          </div>
        ) : null}

        <div className="pt-2 text-center">
          <button
            type="button"
            onClick={() => {
              setMode((m) => (m === "signin" ? "signup" : "signin"));
              setError(null);
            }}
            className="type-small text-accent-text hover:underline cursor-pointer"
          >
            {mode === "signin" ? "Need an account? Sign up" : "Already have an account? Sign in"}
          </button>
        </div>
      </div>
    </div>
  );
}
