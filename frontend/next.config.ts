import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "images.unsplash.com", pathname: "/photo-*" },
      { protocol: "https", hostname: "www.bennett.edu.in", pathname: "/wp-content/uploads/2021/07/A-Block-Administrative-block.jpg", search: "" },
    ],
  },
  // Quick Tunnel hostnames rotate. Allow their single-label subdomains while
  // the development preview is running.
  allowedDevOrigins: ["*.trycloudflare.com"],
  // Keep browser requests same-origin. Locally Next.js forwards API calls to
  // FastAPI; Vercel Services handles /api at the project edge.
  async rewrites() {
    if (process.env.VERCEL) return [];
    const backendUrl = process.env.FINDLY_BACKEND_URL?.trim() || "http://127.0.0.1:8000";
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl.replace(/\/+$/, "")}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
