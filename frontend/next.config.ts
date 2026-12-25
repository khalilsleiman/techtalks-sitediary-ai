import type { NextConfig } from "next";

// Only staging routes browser requests through the frontend origin.
function stagingOrigin() {
  if (process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") !== "/api") {
    return null;
  }

  const value = process.env.RENDER_API_URL?.trim().replace(/\/$/, "");
  const url = value && URL.canParse(value) ? new URL(value) : null;
  // Allow HTTP only for local integration checks against a loopback server.
  const local =
    url && !process.env.VERCEL &&
    ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
  if (
    !url ||
    url.origin !== value ||
    (url.protocol !== "https:" && !(local && url.protocol === "http:"))
  ) {
    throw new Error(
      "Set RENDER_API_URL to the canonical HTTPS backend origin without a path when NEXT_PUBLIC_API_URL=/api.",
    );
  }
  return url.origin;
}

const upstream = stagingOrigin();
const source = "/api/:path*";

const nextConfig: NextConfig = {
  async rewrites() {
    return upstream ? [{ source, destination: `${upstream}/:path*` }] : [];
  },
  async headers() {
    if (!upstream) return [];
    return [
      {
        source,
        headers: [
          { key: "Cache-Control", value: "private, no-store" },
          { key: "Vercel-CDN-Cache-Control", value: "no-store" },
        ],
      },
    ];
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
