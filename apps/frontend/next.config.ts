import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  experimental: {
    // Run PostCSS without a separate localhost connection.
    turbopackPluginRuntimeStrategy: "workerThreads",
  },
  async rewrites() {
    const backend = (process.env.DESKLINE_BACKEND_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
    return [
      {
        source: "/api/voice/token",
        destination: `${backend}/api/voice/token`,
      },
    ];
  },
};

export default nextConfig;
