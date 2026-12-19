import type { NextConfig } from "next";

// The browser talks only to this site; Next passes the two calls on to FastAPI, so no cross-site permission is needed
// and the API's address never reaches the page.
const api = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [
      { source: "/api/ask", destination: `${api}/ask` },
      { source: "/api/agent", destination: `${api}/agent` },
    ];
  },
};

export default nextConfig;
