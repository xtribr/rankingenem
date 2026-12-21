// Force rebuild: 2025-12-26 HTTPS fix v2
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Manter os tamanhos padrão e gerar o ícone de instalação a partir da marca existente.
  images: { imageSizes: [32, 48, 64, 96, 128, 192, 256, 384] },
  output: "standalone",
};

export default nextConfig;
