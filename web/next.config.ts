import type { NextConfig } from "next";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8010";

const config: NextConfig = {
  // The browser only talks to this origin; /api is forwarded to FastAPI, so no CORS setup.
  rewrites: async () => [{ source: "/api/:path*", destination: `${API_URL}/:path*` }],
  // The default is 30s, shorter than a rate-limited LLM call that is being retried.
  experimental: { proxyTimeout: 120_000 },
};

export default config;
