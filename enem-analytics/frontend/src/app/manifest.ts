import type { MetadataRoute } from 'next';

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: 'Ranking ENEM · XTRI',
    short_name: 'XTRI ENEM',
    lang: 'pt-BR',
    description: 'Ranking, notas e habilidades das escolas por edição do ENEM.',
    start_url: '/',
    scope: '/',
    display: 'standalone',
    background_color: '#f5f8fb',
    theme_color: '#061927',
    icons: [
      { src: '/_next/image?url=%2Ficon.png&w=192&q=75', sizes: '192x192' },
      { src: '/icon.png', sizes: '512x512', type: 'image/png' },
    ],
  };
}
