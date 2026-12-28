"use client";

import { useRouter } from "next/navigation";
import { Check } from "lucide-react";
import { useFollowAgent, useMe } from "@/lib/queries";
import { showToast } from "@/components/ui/Toast";

export function FollowButton({ id, name, following }: { id: string; name: string; following: boolean }) {
  const router = useRouter();
  const { data: user } = useMe();
  const follow = useFollowAgent();
  const on = follow.isPending ? follow.variables.on : following; // shows at once
  return (
    <button type="button" className="follow" aria-pressed={on} aria-label={on ? `Stop following ${name}` : `Follow ${name}`} onClick={() => (user
      ? follow.mutate({ id, on: !on }, { onError: () => showToast({ title: "Not saved", description: "Try again.", tone: "bad" }) })
      : router.push("/signin/"))}>
      {on ? <><Check aria-hidden="true" />Following</> : "Follow"}
    </button>
  );
}
