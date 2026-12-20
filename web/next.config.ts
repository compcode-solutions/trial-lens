import type { NextConfig } from "next";

// The browser talks only to this site; Next passes the two calls on to FastAPI, so no cross-site permission is needed
// and the API's address never reaches the page.
const api = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  output: "standalone",
  // Next gives up after 30 s by default; a real model took 17 s once and over 30 s the next time, an agent asks it several times.
  experimental: { proxyTimeout: 180_000 },
  async rewrites() {
    return [
      { source: "/api/ask", destination: `${api}/ask` },
      { source: "/api/agent", destination: `${api}/agent` },
    ];
  },
};

export default nextConfig;
