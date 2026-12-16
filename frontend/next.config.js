/** @type {import('next').NextConfig} */
const nextConfig = {
  // Emits a minimal self-contained server in .next/standalone (used by the Dockerfile).
  output: "standalone",
  reactStrictMode: true,
};

module.exports = nextConfig;