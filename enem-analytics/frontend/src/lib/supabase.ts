/**
 * Supabase client and auth utilities for the ranking ENEM frontend.
 */

import {
  createClient,
  type SupabaseClient,
} from '@supabase/supabase-js';
import type { Session } from '@supabase/supabase-js';

import { getApiBase } from './api-base';
import { fetchValidatedProfile } from './auth-profile';

let client: SupabaseClient | null = null;

export function getSupabaseClient(): SupabaseClient | null {
  if (client) return client;

  const url = process.env.NEXT_PUBLIC_SUPABASE_URL?.trim();
  const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY?.trim();

  if (!url || !key) return null;

  try {
    const parsed = new URL(url);

    if (!['http:', 'https:'].includes(parsed.protocol)) return null;
    if (parsed.hostname.endsWith('.invalid')) return null;
    if (parsed.username || parsed.password) return null;
    if (parsed.search || parsed.hash) return null;
    if (/placeholder|^your[-_]/i.test(key)) return null;

    client = createClient(url, key, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    });

    return client;
  } catch {
    return null;
  }
}

export function requireSupabaseClient(): SupabaseClient {
  const configured = getSupabaseClient();

  if (!configured) {
    throw new Error('Serviço de autenticação indisponível.');
  }

  return configured;
}

// User profile type (matches Supabase profiles table)
export interface UserProfile {
  id: string;
  codigo_inep: string;
  nome_escola: string;
  is_admin: boolean;
  is_active?: boolean;
  created_at?: string;
  updated_at?: string;
}

// Extended user type with email from auth
export interface User {
  id: string;
  email: string;
  codigo_inep: string;
  nome_escola: string;
  is_admin: boolean;
  is_active: boolean;
  created_at: string;
}

/**
 * Sign in with email and password
 */
export async function signIn(email: string, password: string) {
  const configured = requireSupabaseClient();
  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL?.trim() ?? '';
  const isLocalSupabase = supabaseUrl.includes('127.0.0.1') || supabaseUrl.includes('localhost');

  if (isLocalSupabase) {
    try {
      await fetch(`${supabaseUrl}/auth/v1/health`, {
        method: 'GET',
        cache: 'no-store',
      });
    } catch {
      throw new Error(
        'Não foi possível conectar ao Supabase Auth local. Inicie o Supabase local ou ajuste NEXT_PUBLIC_SUPABASE_URL.'
      );
    }
  }

  const { data, error } = await configured.auth.signInWithPassword({
    email,
    password,
  });

  if (error) {
    throw new Error(error.message);
  }

  return data;
}

/**
 * Sign out the current user
 */
export async function signOut() {
  const configured = getSupabaseClient();
  if (!configured) return;

  const { error } = await configured.auth.signOut();
  if (error) {
    throw new Error(error.message);
  }
}

/**
 * Get current session
 */
export async function getSession() {
  const configured = getSupabaseClient();
  if (!configured) return null;

  const { data, error } = await configured.auth.getSession();
  if (error) {
    throw new Error(error.message);
  }
  return data.session;
}

/**
 * Get user from session using the backend as the source of truth.
 */
export async function getUserFromSession(session: Session): Promise<User> {
  const profile = await fetchValidatedProfile(session.access_token, { apiBase: getApiBase() });
  return {
    id: profile.id,
    email: profile.email || session.user.email || '',
    codigo_inep: profile.codigo_inep,
    nome_escola: profile.nome_escola,
    is_admin: profile.is_admin,
    is_active: profile.is_active,
    created_at: session.user.created_at,
  };
}

/**
 * Get access token for API calls
 */
export async function getAccessToken(): Promise<string | null> {
  const configured = getSupabaseClient();
  if (!configured) return null;

  const { data: { session } } = await configured.auth.getSession();
  return session?.access_token || null;
}

/**
 * Request password reset email
 */
export async function resetPassword(email: string) {
  const configured = requireSupabaseClient();

  const { error } = await configured.auth.resetPasswordForEmail(email, {
    redirectTo: `${window.location.origin}/reset-password`,
  });

  if (error) {
    throw new Error(error.message);
  }
}

/**
 * Update password (after reset)
 */
export async function updatePassword(newPassword: string) {
  const configured = requireSupabaseClient();

  const { error } = await configured.auth.updateUser({
    password: newPassword,
  });

  if (error) {
    throw new Error(error.message);
  }
}

/**
 * Subscribe to auth state changes
 */
export function onAuthStateChange(
  callback: (event: string, session: unknown) => void
) {
  const configured = getSupabaseClient();
  if (!configured) return null;

  return configured.auth.onAuthStateChange(callback);
}
