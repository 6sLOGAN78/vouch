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
