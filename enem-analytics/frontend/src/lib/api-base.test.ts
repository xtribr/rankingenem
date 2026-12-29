import { afterEach, describe, expect, it, vi } from 'vitest';

import { buildApiUrlOrNull, getApiBase, resolveApiBase } from './api-base';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe('resolveApiBase', () => {
  it('aceita URL HTTPS válida', () => {
    expect(resolveApiBase('https://api.school.example')).toBe('https://api.school.example');
  });

  it('remove barra final', () => {
    expect(resolveApiBase('https://api.school.example/')).toBe('https://api.school.example');
    expect(resolveApiBase('https://api.school.example///')).toBe('https://api.school.example');
  });

  it('remove espaços externos', () => {
    expect(resolveApiBase('  https://api.school.example  ')).toBe('https://api.school.example');
  });

  it.each([undefined, '', '   '])('retorna null para ausência (%s)', (value) => {
    expect(resolveApiBase(value)).toBeNull();
  });

  it('rejeita URL inválida', () => {
    expect(resolveApiBase('not a url')).toBeNull();
  });

  it.each(['ftp://api.school.example', 'javascript:alert(1)', 'file:///tmp/x'])(
    'rejeita protocolo inadequado (%s)',
    (value) => {
      expect(resolveApiBase(value)).toBeNull();
    },
  );

  it('rejeita credenciais embutidas', () => {
    expect(resolveApiBase('https://user:pass@api.school.example')).toBeNull();
  });

  it('rejeita query string e hash', () => {
    expect(resolveApiBase('https://api.school.example?x=1')).toBeNull();
    expect(resolveApiBase('https://api.school.example#section')).toBeNull();
  });

  it('aceita URL sintática do CI', () => {
    expect(resolveApiBase('https://api.invalid')).toBe('https://api.invalid');
  });
});

describe('getApiBase', () => {
  it('falha controladamente em produção sem base', () => {
    vi.stubEnv('NODE_ENV', 'production');
    vi.stubEnv('NEXT_PUBLIC_API_URL', '');
    expect(() => getApiBase()).toThrow('Serviço da API indisponível.');
  });

  it('usa fallback local em desenvolvimento quando o bundle o preserva', () => {
    vi.stubEnv('NODE_ENV', 'development');
    vi.stubEnv('NEXT_PUBLIC_API_URL', '');
    expect(getApiBase()).toBe('http://localhost:8000');
  });

  it('prioriza base configurada mesmo em desenvolvimento', () => {
    vi.stubEnv('NODE_ENV', 'development');
    vi.stubEnv('NEXT_PUBLIC_API_URL', 'https://api.school.example/');
    expect(getApiBase()).toBe('https://api.school.example');
  });
});

describe('consumidores sem configuração', () => {
  it('importar helpers SEO e ranking sem configuração não lança exceção', async () => {
    vi.stubEnv('NODE_ENV', 'production');
    vi.stubEnv('NEXT_PUBLIC_API_URL', '');
    vi.resetModules();
    await expect(import('./school-seo')).resolves.toBeDefined();
    await expect(import('./ranking-geo')).resolves.toBeDefined();
  });

  it('fetch mockado utiliza exatamente a base configurada', async () => {
    vi.stubEnv('NODE_ENV', 'production');
    vi.stubEnv('NEXT_PUBLIC_API_URL', 'https://api.school.example/');
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ codigo_inep: '00000001', nome_escola: 'Escola' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);
    vi.resetModules();
    const { getPublicSchoolSeoSummary } = await import('./school-seo');

    await getPublicSchoolSeoSummary('00000001');

    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][0]).toBe(
      'https://api.school.example/api/schools/00000001/summary',
    );
  });

  it('link de roadmap indisponível retorna null sem crash', () => {
    vi.stubEnv('NODE_ENV', 'production');
    vi.stubEnv('NEXT_PUBLIC_API_URL', '');
    expect(buildApiUrlOrNull('/api/tri-lists/download/file/CN/a/b.pdf')).toBeNull();

    vi.stubEnv('NEXT_PUBLIC_API_URL', 'https://api.school.example');
    expect(buildApiUrlOrNull('/api/tri-lists/download/file/CN/a/b.pdf')).toBe(
      'https://api.school.example/api/tri-lists/download/file/CN/a/b.pdf',
    );
  });
});
