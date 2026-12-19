import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/evals/last.json", destination: "/api/evals-last" }];
  },
};

export default nextConfig;