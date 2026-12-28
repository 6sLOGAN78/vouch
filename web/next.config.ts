import type { NextConfig } from "next";

const dev = process.env.NODE_ENV === "development";

// The built site is plain files that FastAPI serves. While developing, `next dev` passes API calls on to a running
// Vouch server, so every screen is always seen with real data.
// It must listen on 127.0.0.1 only (`-H`): the local demo trusts whoever is on this computer, and this passes them on.
const nextConfig: NextConfig = {
  output: dev ? undefined : "export",
  trailingSlash: true,
  images: { unoptimized: true },
  reactStrictMode: true,
  devIndicators: false,
  skipTrailingSlashRedirect: dev,
  ...(dev && {
    rewrites: async () => [{ source: "/v1/:path*", destination: `${process.env.VOUCH_SERVER ?? "http://127.0.0.1:8000"}/v1/:path*` }],
  }),
};

export default nextConfig;
