import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // The pre-finals staging pages were retired; their useful parts now live in the finals screens.
  async redirects() {
    const to = (dest: string, ...srcs: string[]) => srcs.map((source) => ({ source, destination: dest, permanent: false }));
    return [
      ...to("/", "/overview", "/geographic", "/rdhs", "/rdhs/:path*", "/forecasting"),
      ...to("/data", "/environment", "/data-quality", "/system"),
      ...to("/proof", "/model"),
      ...to("/bulletin", "/alerts"),
    ];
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
