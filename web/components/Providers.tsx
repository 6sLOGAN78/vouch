"use client";

import * as React from "react";
import { MotionConfig } from "motion/react";
import { useCalm } from "@/lib/motion";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { VouchToastProvider } from "@/components/ui/Toast";

export function Providers({ children }: { children: React.ReactNode }) {
  const [calm] = useCalm();
  const [queryClient] = React.useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 10_000,
            refetchOnWindowFocus: false,
            retry: 1,
          },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion={calm ? "always" : "never"}>
        <VouchToastProvider>{children}</VouchToastProvider>
      </MotionConfig>
    </QueryClientProvider>
  );
}
