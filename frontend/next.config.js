/** @type {import('next').NextConfig} */
const nextConfig = {
  // Tailwind v4 via Turbopack: run the Tailwind loader over our CSS so that
  // `@import "tailwindcss"` and the `@theme` block in globals.css are compiled
  // into real utility classes. Without this, Turbopack passes the CSS through
  // untransformed and no utilities (bg-rose, flex, …) are generated.
  turbopack: {
    rules: {
      './app/globals.css': {
        loaders: ['@tailwindcss/turbopack'],
        as: '*.css',
      },
    },
  },

  // In development, proxy the API to the FastAPI backend so there is no CORS
  // and no hardcoded host in the frontend (CLAUDE.md hard rule 4).
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: 'http://localhost:8000/:path*',
      },
    ];
  },
};

module.exports = nextConfig;
