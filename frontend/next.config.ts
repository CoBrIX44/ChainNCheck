import type { NextConfig } from "next";

// Browser calls /api/* on the web origin; Next proxies to FastAPI so the session cookie is first-party.
const API_URL = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  // hidden for demo recordings (playwright.demo.config.ts); errors are still surfaced
  ...(process.env.HIDE_DEV_INDICATOR ? { devIndicators: false as const } : {}),
  partialPrefetching: true,
  output: "standalone",
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
  },
};

export default nextConfig;
