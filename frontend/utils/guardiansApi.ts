import { supabase } from './supabaseClient';

/**
 * Client-side entry point for the Guardians control plane.
 *
 * Requests go to the server-side proxy (`/api/guardians/...`) carrying the
 * operator's Supabase access token; the proxy swaps that for the admin key, so
 * no credential ever reaches the browser bundle.
 */
export async function guardiansFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const {
    data: { session },
  } = await supabase.auth.getSession();

  const headers = new Headers(init.headers);
  if (session?.access_token) {
    headers.set('Authorization', `Bearer ${session.access_token}`);
  }

  return fetch(`/api/guardians${path}`, { ...init, headers });
}

/** Convenience for the JSON POST/PATCH/DELETE calls the control room makes. */
export async function guardiansSend(
  path: string,
  method: 'POST' | 'PATCH' | 'DELETE',
  payload?: unknown,
): Promise<Response> {
  return guardiansFetch(path, {
    method,
    headers: payload === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
}
