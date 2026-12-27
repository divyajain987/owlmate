import type { NextConfig } from "next";

// `npm run build` makes plain static files in out/, which the Python app serves, so OwlMate is still
// one process and Node is only needed to build the screens. `npm run dev` runs a live-reloading
// server that forwards /api to the Python app on port 8765 (start that first).
const dev = process.env.NODE_ENV === "development";

const config: NextConfig = {
  trailingSlash: true,          // /login/ is out/login/index.html, which the Python app can serve
  skipTrailingSlashRedirect: true,
  images: { unoptimized: true },
  poweredByHeader: false,
  ...(dev
    ? {
        async rewrites() {
          return [{ source: "/api/:path*", destination: "http://127.0.0.1:8765/api/:path*" }];
        },
      }
    : { output: "export" as const }),
};

export default config;
