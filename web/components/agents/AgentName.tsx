"use client";

import { shortName } from "@/lib/fields";
import { useLook } from "@/lib/looks";

/** The name its owner chose to show, or the short signed name. */
export const AgentName = ({ name }: { name: string }) => <>{useLook(name)?.title ?? shortName(name)}</>;
