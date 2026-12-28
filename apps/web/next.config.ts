import path from "node:path";
import type { NextConfig } from "next";

// The browser calls the API on the web app's own origin, so no CORS and no public API address.
const apiUrl = process.env.HOWSURE_API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  turbopack: {
    root: path.join(__dirname, "../.."),
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
  transpilePackages: ["@howsure/api-client"],
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${apiUrl}/v1/:path*` }];
  },
};

export default nextConfig;
