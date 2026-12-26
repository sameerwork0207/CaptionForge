/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  ...(process.env.NEXT_PUBLIC_CAPTIONFORGE_MODE === "beta" ? { output: "export" } : {}),
  // Lets automated E2E builds (which bake in a different API URL) use a separate
  // output directory without overwriting the normal `.next` build.
  distDir: process.env.NEXT_DIST_DIR || ".next",
};

export default nextConfig;
