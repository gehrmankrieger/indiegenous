import type { NextConfig } from "next";

// Sent with every page: no framing by other sites (clickjacking), no content-type guessing,
// no full addresses leaked to other sites, and no access to the camera, microphone or
// location.
const securityHeaders = [
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  // Game art and avatars come straight from Steam's image servers, already sized; they are
  // not resized here.
  images: {
    unoptimized: true,
    remotePatterns: [{ protocol: "https", hostname: "**.steamstatic.com" }],
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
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
