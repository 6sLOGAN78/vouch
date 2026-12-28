import * as React from "react";
import { isApiError } from "@/lib/api";

export const problemText = (error: unknown): string => (isApiError(error) ? error.problem.detail || error.problem.title : "That did not work. Try again.");

/** When the server says a public name is missing, ask for it and then send again. */
export function useNameFirst() {
  const [again, setAgain] = React.useState<(() => void) | null>(null);
  return {
    open: again !== null,
    catchError: (retry: () => void) => (error: unknown) => { if (isApiError(error) && error.code === "NAME_NEEDED") setAgain(() => retry); },
    dialog: { open: again !== null, onClose: () => setAgain(null), onDone: () => { again?.(); setAgain(null); } },
  };
}
