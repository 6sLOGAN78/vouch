import type { NextConfig } from "next";

const sampleEnabled = process.env.NEXT_PUBLIC_SAMPLE === "1";

const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: {
    unoptimized: true,
  },
  reactStrictMode: true,
  devIndicators: false,
  env: {
    NEXT_PUBLIC_SAMPLE: sampleEnabled ? "1" : "0",
  },
  turbopack: {
    resolveAlias: {
      "@/lib/sample-handler": sampleEnabled
        ? "./lib/sample/index.ts"
        : "./lib/sample-disabled.ts",
    },
  },
};

export default nextConfig;
