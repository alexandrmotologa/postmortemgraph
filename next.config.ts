import path from "path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  outputFileTracingRoot: path.join(__dirname),
  async rewrites() {
    if (process.env.VERCEL !== "1") {
      return [
        {
          source: "/api/:path*",
          destination: "http://127.0.0.1:8000/api/:path*",
        },
        {
          source: "/health",
          destination: "http://127.0.0.1:8000/health",
        },
      ];
    }
    return [];
  },
};

export default nextConfig;
