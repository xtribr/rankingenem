export function resolveApiBase(
  raw: string | undefined,
): string | null {
  const value = raw?.trim();
  if (!value) return null;

  try {
    const url = new URL(value);

    if (!['http:', 'https:'].includes(url.protocol)) return null;
    if (url.username || url.password) return null;
    if (url.search || url.hash) return null;

    return value.replace(/\/+$/, '');
  } catch {
    return null;
  }
}

export function getApiBase(): string {
  const raw = process.env.NEXT_PUBLIC_API_URL;

  if (!raw?.trim() && process.env.NODE_ENV === 'development') {
    return 'http://localhost:8000';
  }

  const base = resolveApiBase(raw);

  if (!base) {
    throw new Error('Serviço da API indisponível.');
  }

  return base;
}

export function buildApiUrlOrNull(path: string): string | null {
  try {
    return `${getApiBase()}${path}`;
  } catch {
    return null;
  }
}
