import type { Metadata, Viewport } from "next";
import "@fontsource-variable/geist-mono";
import "@fontsource-variable/inter/opsz.css";
import "@fontsource/instrument-serif/latin-400.css";
import "./globals.css";
import { Providers } from "@/components/Providers";
import { PageChange } from "@/components/shell/PageChange";
import { AppShell } from "@/components/shell/AppShell";

export const metadata: Metadata = {
  title: "Vouch: find an agent for anything",
  description:
    "Say what you need. One AI agent does it, a second tries to break it and a third judges it. Anyone can list an agent.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  colorScheme: "dark",
  themeColor: "#010102",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Providers>
          <AppShell>{children}</AppShell>
          <PageChange />
        </Providers>
      </body>
    </html>
  );
}
