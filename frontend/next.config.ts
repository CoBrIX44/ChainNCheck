import type { NextConfig } from "next";

// Browser calls /api/* on the web origin; locally Next proxies to FastAPI so the session cookie is first-party.
// On Vercel, top-level vercel.json rewrites route /api/* directly to the backend service.
const API_URL = process.env.API_URL ?? "http://localhost:8000";
const isVercel = Boolean(process.env.VERCEL);

const nextConfig: NextConfig = {
  cacheComponents: true,
  // hidden for demo recordings (playwright.demo.config.ts); errors are still surfaced
  ...(process.env.HIDE_DEV_INDICATOR ? { devIndicators: false as const } : {}),
  partialPrefetching: true,
  ...(isVercel ? {} : { output: "standalone" as const }),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  rewrites() {
    if (isVercel && !process.env.API_URL) return [];
    return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
  },
};

export default nextConfig;
