'use client';

export const RANKING_APP_IOS_URL =
  'https://apps.apple.com/br/app/ranking-das-escolas/id6850365081';

export const RANKING_APP_ANDROID_URL =
  'https://play.google.com/store/apps/details?id=com.xtri.rankingdasescolas';

type AppStore = 'ios' | 'android';
type AppStorePosition = 'hero' | 'banner' | 'footer';

type GtagFn = (command: 'event', name: string, params: Record<string, string>) => void;

function trackAppClick(store: AppStore, position: AppStorePosition): void {
  if (typeof window === 'undefined') return;
  const { gtag } = window as unknown as { gtag?: GtagFn };
  if (typeof gtag !== 'function') return;
  try {
    gtag('event', 'app_store_click', {
      app: 'ranking_das_escolas',
      store,
      position,
    });
  } catch {
    // analytics must never block navigation
  }
}

function AppleIcon({ size = 20, className }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="currentColor"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      <path d="M16.365 1.43c0 1.14-.493 2.27-1.177 3.08-.744.9-1.99 1.57-2.987 1.57-.12 0-.23-.02-.3-.03-.01-.06-.04-.22-.04-.39 0-1.15.572-2.27 1.206-2.98.804-.94 2.142-1.64 3.248-1.68.03.13.05.28.05.43zm4.565 15.71c-.03.07-.463 1.58-1.518 3.12-.945 1.34-1.94 2.71-3.43 2.71-1.517 0-1.9-.88-3.63-.88-1.698 0-2.302.91-3.67.91-1.377 0-2.332-1.26-3.428-2.8-1.287-1.82-2.323-4.63-2.323-7.28 0-4.28 2.797-6.55 5.552-6.55 1.448 0 2.675.95 3.6.95.865 0 2.222-1.01 3.902-1.01.613 0 2.886.06 4.374 2.19-.13.09-2.383 1.37-2.383 4.19 0 3.26 2.854 4.42 2.955 4.45z" />
    </svg>
  );
}

function AndroidIcon({ size = 20, className }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="currentColor"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      <path d="M17.523 15.341a.88.88 0 1 1 0-1.76.88.88 0 0 1 0 1.76m-11.046 0a.88.88 0 1 1 0-1.76.88.88 0 0 1 0 1.76m11.405-6.02 1.997-3.459a.416.416 0 0 0-.152-.567.416.416 0 0 0-.568.152L17.136 8.95a11.9 11.9 0 0 0-5.136-1.14 11.9 11.9 0 0 0-5.136 1.14L4.841 5.447a.416.416 0 0 0-.568-.152.416.416 0 0 0-.152.567l1.997 3.459C2.688 11.186.343 14.658 0 18.761h24c-.343-4.103-2.688-7.575-6.118-9.44" />
    </svg>
  );
}

export function AppDownloadCard({
  variant = 'banner',
}: {
  variant?: 'hero' | 'banner' | 'compact';
}) {
  if (variant === 'hero') {
    return (
      <div
        aria-label="Baixar o app RANKING das ESCOLAS"
        className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/15 bg-white/[0.06] p-3"
      >
        <div className="flex min-w-0 items-center gap-3">
          <img
            src="/app-ranking-icon.svg"
            alt=""
            width={36}
            height={36}
            className="h-9 w-9 shrink-0 rounded-[10px] border border-white/15"
          />
          <div className="min-w-0 text-left">
            <p className="text-xs font-semibold leading-tight text-white">App RANKING das ESCOLAS</p>
            <p className="text-xs leading-tight text-slate-300">Grátis no iOS e Android</p>
          </div>
        </div>
        <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto">
          <a
            href={RANKING_APP_IOS_URL}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Baixar app RANKING das ESCOLAS na App Store"
            onClick={() => trackAppClick('ios', 'hero')}
            className="inline-flex min-h-[40px] items-center justify-center gap-2 rounded-xl bg-white px-3.5 py-2 text-xs font-semibold text-[#061927] transition-colors duration-150 hover:bg-slate-100 whitespace-nowrap"
          >
            <AppleIcon size={15} className="shrink-0 text-[#061927]" />
            <span>App Store</span>
          </a>
          <a
            href={RANKING_APP_ANDROID_URL}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Baixar app RANKING das ESCOLAS no Google Play"
            onClick={() => trackAppClick('android', 'hero')}
            className="inline-flex min-h-[40px] items-center justify-center gap-2 rounded-xl bg-white px-3.5 py-2 text-xs font-semibold text-[#061927] transition-colors duration-150 hover:bg-slate-100 whitespace-nowrap"
          >
            <AndroidIcon size={16} className="shrink-0 text-[#15803d]" />
            <span>Google Play</span>
          </a>
        </div>
      </div>
    );
  }

  if (variant === 'compact') {
    return (
      <div className="flex flex-col gap-4 rounded-2xl border border-[#16344a] bg-[#061927] p-4 text-white sm:flex-row sm:items-center sm:justify-between sm:p-5">
        <div className="flex items-center gap-3">
          <img
            src="/app-ranking-icon.svg"
            alt="Ícone do app RANKING das ESCOLAS"
            width={44}
            height={44}
            className="h-11 w-11 shrink-0 rounded-xl border border-white/15"
          />
          <div>
            <p className="text-sm font-semibold leading-tight text-white">Baixe o app RANKING das ESCOLAS</p>
            <p className="mt-0.5 text-xs text-slate-300">Grátis para iPhone e Android</p>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:flex">
          <a
            href={RANKING_APP_IOS_URL}
            target="_blank"
            rel="noopener noreferrer"
            onClick={() => trackAppClick('ios', 'footer')}
            className="inline-flex min-h-[40px] items-center justify-center gap-2 rounded-xl bg-white px-3.5 py-2 text-xs font-semibold text-[#061927] transition-colors duration-150 hover:bg-slate-100 whitespace-nowrap"
          >
            <AppleIcon size={15} className="shrink-0 text-[#061927]" />
            <span>App Store</span>
          </a>
          <a
            href={RANKING_APP_ANDROID_URL}
            target="_blank"
            rel="noopener noreferrer"
            onClick={() => trackAppClick('android', 'footer')}
            className="inline-flex min-h-[40px] items-center justify-center gap-2 rounded-xl bg-white px-3.5 py-2 text-xs font-semibold text-[#061927] transition-colors duration-150 hover:bg-slate-100 whitespace-nowrap"
          >
            <AndroidIcon size={16} className="shrink-0 text-[#15803d]" />
            <span>Google Play</span>
          </a>
        </div>
      </div>
    );
  }

  return (
    <section
      id="baixar-app"
      aria-labelledby="app-ranking-banner-title"
      className="rounded-3xl border border-[#16344a] bg-[#061927] p-6 text-white sm:p-7"
    >
      <div className="grid gap-6 lg:grid-cols-[auto_1fr_auto] lg:items-center">
        <img
          src="/app-ranking-icon.svg"
          alt="Ícone do aplicativo RANKING das ESCOLAS"
          width={80}
          height={80}
          className="h-16 w-16 shrink-0 rounded-[20px] border border-white/15 sm:h-20 sm:w-20"
        />
        <div className="min-w-0">
          <p className="font-mono text-xs uppercase tracking-wider text-[#7fe0ff]">
            APP OFICIAL · IOS E ANDROID · GRÁTIS
          </p>
          <h2
            id="app-ranking-banner-title"
            className="mt-1.5 text-2xl font-semibold leading-tight tracking-tight text-white sm:text-[28px]"
          >
            O Ranking das Escolas agora no seu celular
          </h2>
          <p className="mt-2 max-w-xl text-sm leading-6 text-slate-300">
            Consulte a posição nacional, as notas TRI por área e a evolução de 2018 a 2025 das
            escolas brasileiras. Salve favoritas e compare duas escolas lado a lado.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <span className="rounded-lg border border-white/12 bg-white/[0.06] px-2.5 py-1 text-xs text-slate-200">
              Busca por nome ou código INEP
            </span>
            <span className="rounded-lg border border-white/12 bg-white/[0.06] px-2.5 py-1 text-xs text-slate-200">
              Série histórica 2018–2025
            </span>
            <span className="rounded-lg border border-white/12 bg-white/[0.06] px-2.5 py-1 text-xs text-slate-200">
              Comparativo entre escolas
            </span>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:flex lg:flex-col">
          <a
            href={RANKING_APP_IOS_URL}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Baixar app RANKING das ESCOLAS na App Store para iPhone"
            onClick={() => trackAppClick('ios', 'banner')}
            className="inline-flex min-h-[52px] min-w-[196px] items-center justify-center gap-3 rounded-xl bg-white px-4 py-3 text-[#061927] transition-colors duration-150 hover:bg-slate-100 lg:justify-start"
          >
            <AppleIcon size={22} className="shrink-0 text-[#061927]" />
            <span className="flex flex-col text-left leading-tight">
              <span className="text-[11px] font-normal leading-none text-slate-600">Baixar na</span>
              <span className="mt-0.5 text-[15px] font-semibold leading-tight text-[#061927]">App Store</span>
            </span>
          </a>
          <a
            href={RANKING_APP_ANDROID_URL}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Baixar app RANKING das ESCOLAS no Google Play para Android"
            onClick={() => trackAppClick('android', 'banner')}
            className="inline-flex min-h-[52px] min-w-[196px] items-center justify-center gap-3 rounded-xl bg-white px-4 py-3 text-[#061927] transition-colors duration-150 hover:bg-slate-100 lg:justify-start"
          >
            <AndroidIcon size={22} className="shrink-0 text-[#15803d]" />
            <span className="flex flex-col text-left leading-tight">
              <span className="text-[11px] font-normal leading-none text-slate-600">Disponível no</span>
              <span className="mt-0.5 text-[15px] font-semibold leading-tight text-[#061927]">Google Play</span>
            </span>
          </a>
        </div>
      </div>
    </section>
  );
}
