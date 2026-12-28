import * as React from "react";
import { cn } from "@/lib/cn";

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  rounded?: "sm" | "md" | "lg";
}

const RADIUS = {
  sm: "rounded-[4px]",
  md: "rounded-lg",
  lg: "rounded-xl",
};

export function Skeleton({ className, rounded = "md", ...props }: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={cn("skeleton", RADIUS[rounded], className)}
      {...props}
    />
  );
}

/** A list that is still loading, in the shape of its rows. */
export const RowsLoading = () => (
  <div aria-hidden="true">{[46, 62, 38, 54, 42].map((w) => <div key={w} className="row-loading"><Skeleton className="h-4 w-4" /><Skeleton className="h-3" style={{ width: `${w}%` }} /></div>)}</div>
);
