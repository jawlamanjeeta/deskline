import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  experimental: {
    // Run PostCSS without a separate localhost connection.
    turbopackPluginRuntimeStrategy: "workerThreads",
  },
  async rewrites() {
    return [
      {
        source: "/api/voice/token",
        destination: "http://127.0.0.1:8000/api/voice/token",
      },
    ];
  },
};

export default nextConfig;
