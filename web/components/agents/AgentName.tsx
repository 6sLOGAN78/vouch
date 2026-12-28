"use client";

import { shortName } from "@/lib/fields";
import { useLook } from "@/lib/looks";

/** The name its owner chose to show. A chosen name always has its owner beside it, because only the signed name is proven. */
export function AgentName({ name }: { name: string }) {
  const title = useLook(name)?.title;
  const short = shortName(name);
  return <span title={name}>{title && title !== short ? <>{title} <small className="signed">{name.split("/")[0]}</small></> : short}</span>;
}
