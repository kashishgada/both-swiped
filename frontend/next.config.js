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

  // Proxy the API to the FastAPI backend so there is no CORS and no hardcoded
  // host in the frontend (CLAUDE.md hard rule 4). The target is an env var:
  // locally it defaults to the dev backend; in production (Vercel) BACKEND_URL
  // points at the deployed API, e.g. https://both-swiped-api.onrender.com.
  async rewrites() {
    const backend = process.env.BACKEND_URL || 'http://localhost:8000';
    return [
      {
        source: '/api/:path*',
        destination: `${backend}/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
