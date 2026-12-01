import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  turbopack: { root: process.cwd() },
  ...(process.env.NEXT_OUTPUT_STATIC === "true"
    ? { output: "export" as const }
    : {}),
};

export default nextConfig;
