"use client";

import { Moon, Sun } from "lucide-react";
import { useTheme } from "@/lib/theme";

export function ThemeSwitch() {
  const [theme, choose] = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  const Icon = theme === "dark" ? Sun : Moon;
  return (
    <button
      type="button"
      aria-label={`Use the ${next} version`}
      onClick={() => choose(next)}
      className="vouch-pressable inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-[10px] text-ink-soft hover:bg-surface-subtle hover:text-ink cursor-pointer"
    >
      <Icon className="h-5 w-5" aria-hidden="true" />
    </button>
  );
}
