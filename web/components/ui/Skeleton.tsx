import * as React from "react";
import { cn } from "@/lib/cn";

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  rounded?: "sm" | "md" | "lg";
}

const RADIUS = {
  sm: "rounded-[4px]",
  md: "rounded-[10px]",
  lg: "rounded-[18px]",
};

export function Skeleton({ className, rounded = "md", ...props }: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={cn("animate-pulse bg-edge/70", RADIUS[rounded], className)}
      {...props}
    />
  );
}
