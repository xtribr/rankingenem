import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const { createClientMock } = vi.hoisted(() => ({
  createClientMock: vi.fn(),
}));

vi.mock('@supabase/supabase-js', () => ({
  createClient: createClientMock,
}));

const VALID_URL = 'https://projeto-sintetico.example';
const VALID_KEY = 'sb_anon_synthetic_key';

function validEnv() {
  vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', VALID_URL);
  vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', VALID_KEY);
}

beforeEach(() => {
  createClientMock.mockReset();
  vi.resetModules();
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe('getSupabaseClient', () => {
  it('importar módulo não executa createClient', async () => {
    validEnv();
    await import('./supabase');
    expect(createClientMock).not.toHaveBeenCalled();
  });

  it('retorna null quando URL ausente', async () => {
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', '');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', VALID_KEY);
    const { getSupabaseClient } = await import('./supabase');
    expect(getSupabaseClient()).toBeNull();
  });

  it('retorna null quando chave ausente', async () => {
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', VALID_URL);
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', '');
    const { getSupabaseClient } = await import('./supabase');
    expect(getSupabaseClient()).toBeNull();
  });

  it('retorna null para strings vazias', async () => {
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', '   ');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', '   ');
    const { getSupabaseClient } = await import('./supabase');
    expect(getSupabaseClient()).toBeNull();
  });

  it('retorna null para URL .invalid do CI', async () => {
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', 'https://supabase.invalid');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', 'chave-sintetica');
    const { getSupabaseClient } = await import('./supabase');
    expect(getSupabaseClient()).toBeNull();
  });

  it.each(['ci-placeholder', 'your-anon-key'])(
    'retorna null para chave placeholder (%s)',
    async (key) => {
      vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', VALID_URL);
      vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', key);
      const { getSupabaseClient } = await import('./supabase');
      expect(getSupabaseClient()).toBeNull();
    },
  );

  it('retorna null para URL malformada', async () => {
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', 'nao-e-url');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', VALID_KEY);
    const { getSupabaseClient } = await import('./supabase');
    expect(getSupabaseClient()).toBeNull();
  });

  it('retorna null quando SDK lança exceção', async () => {
    validEnv();
    createClientMock.mockImplementation(() => {
      throw new Error('sdk');
    });
    const { getSupabaseClient } = await import('./supabase');
    expect(getSupabaseClient()).toBeNull();
  });

  it('reutiliza singleton e preserva opções atuais do SDK', async () => {
    validEnv();
    const client = { auth: {} };
    createClientMock.mockReturnValue(client);
    const { getSupabaseClient } = await import('./supabase');

    const first = getSupabaseClient();
    const second = getSupabaseClient();

    expect(first).toBe(client);
    expect(second).toBe(client);
    expect(createClientMock).toHaveBeenCalledOnce();
    expect(createClientMock).toHaveBeenCalledWith(VALID_URL, VALID_KEY, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    });
  });
});

describe('helpers quando não configurado', () => {
  it('sessão, token e subscription retornam null e signOut não tem efeito', async () => {
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', '');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', '');
    const {
      getSession,
      getAccessToken,
      signOut,
      onAuthStateChange,
    } = await import('./supabase');

    await expect(getSession()).resolves.toBeNull();
    await expect(getAccessToken()).resolves.toBeNull();
    await expect(signOut()).resolves.toBeUndefined();
    expect(onAuthStateChange(() => undefined)).toBeNull();
    expect(createClientMock).not.toHaveBeenCalled();
  });

  it('login, reset e update falham com mensagem controlada', async () => {
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', '');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', '');
    const { signIn, resetPassword, updatePassword } = await import('./supabase');

    await expect(signIn('a@b.com', 'x')).rejects.toThrow(
      'Serviço de autenticação indisponível.',
    );
    await expect(resetPassword('a@b.com')).rejects.toThrow(
      'Serviço de autenticação indisponível.',
    );
    await expect(updatePassword('x')).rejects.toThrow(
      'Serviço de autenticação indisponível.',
    );
  });

  it('subscription configurada retorna resultado do SDK', async () => {
    validEnv();
    const subscription = { unsubscribe: vi.fn() };
    const onAuthStateChange = vi.fn(() => ({
      data: { subscription },
    }));
    createClientMock.mockReturnValue({ auth: { onAuthStateChange } });
    const mod = await import('./supabase');

    const result = mod.onAuthStateChange(() => undefined);

    expect(result).toEqual({ data: { subscription } });
    expect(onAuthStateChange).toHaveBeenCalledOnce();
  });
});

describe('requisições públicas e privadas', () => {
  it('requisição pública funciona sem cliente Auth', async () => {
    vi.stubEnv('NEXT_PUBLIC_API_URL', 'https://api.school.example');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', '');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', '');
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);
    const { api } = await import('./api');

    await expect(api.searchSchools('escola')).resolves.toEqual([]);

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toBe('https://api.school.example/api/schools/search?q=escola&limit=20');
    expect(options).toBeUndefined();
  });

  it('requisição privada sem sessão não dispara fetch autenticado', async () => {
    vi.stubEnv('NEXT_PUBLIC_API_URL', 'https://api.school.example');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_URL', '');
    vi.stubEnv('NEXT_PUBLIC_SUPABASE_ANON_KEY', '');
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const { api } = await import('./api');

    await expect(api.getSchool('00000001')).rejects.toThrow(
      'Não foi possível obter sessão. Tente recarregar a página.',
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
