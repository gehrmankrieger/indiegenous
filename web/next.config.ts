import type { NextConfig } from "next";

// Where a page may load things from. Pages are partly prerendered, so their inline scripts
// can't carry a per-request nonce and 'unsafe-inline' has to stay; scripts, forms and requests
// to any other site are blocked. Development needs eval for its error overlay.
const dev = process.env.NODE_ENV === "development";
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: https://*.steamstatic.com",
  "font-src 'self'",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

// Sent with every page: the policy above, no framing by other sites (clickjacking), no content-type guessing,
// no full addresses leaked to other sites, and no access to the camera, microphone or
// location.
const securityHeaders = [
  { key: "Content-Security-Policy", value: contentSecurityPolicy },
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
