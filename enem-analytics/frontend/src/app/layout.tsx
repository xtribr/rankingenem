import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";
import ClientLayout from "@/components/layout/ClientLayout";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const viewport = { width:'device-width', initialScale:1, viewportFit:'cover', themeColor:'#061927' };

export const metadata: Metadata = {
  metadataBase: new URL("https://app.rankingenem.com"),
  title: {
    default: "Portal dos Microdados ENEM — Ranking e Nota TRI por Escola | XTRI",
    template: "%s | XTRI",
  },
  description: "Portal dos Microdados ENEM: ranking por escola, nota TRI, tendências e diagnóstico, a partir dos dados oficiais do INEP.",
  robots: { index: true, follow: true },
  openGraph: {
    siteName: "X-TRI",
    locale: "pt_BR",
    type: "website",
    images: [{ url: "https://rankingenem.com/og.png", width: 1200, height: 630, alt: "Ranking ENEM XTRI" }],
  },
  twitter: { card: "summary_large_image", images: ["https://rankingenem.com/og.png"] },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="pt-BR">
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased bg-slate-50 min-h-screen`}
      >
        <Providers>
          <ClientLayout>{children}</ClientLayout>
        </Providers>
        <script
          dangerouslySetInnerHTML={{ __html: `
            (function () {
              if (location.hostname !== 'app.rankingenem.com' || document.getElementById('ga4-loader')) return;
              const id = 'G-LJVLH86T9B';
              window.dataLayer = window.dataLayer || [];
              window.gtag = window.gtag || function () { window.dataLayer.push(arguments); };
              window.gtag('consent', 'default', {
                ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied'
              });
              window.gtag('js', new Date());
              window.gtag('config', id, { allow_google_signals: false, allow_ad_personalization_signals: false });
              const script = document.createElement('script');
              script.id = 'ga4-loader';
              script.async = true;
              script.src = 'https://www.googletagmanager.com/gtag/js?id=' + id;
              document.head.appendChild(script);
            })();
          ` }}
        />
      </body>
    </html>
  );
}
