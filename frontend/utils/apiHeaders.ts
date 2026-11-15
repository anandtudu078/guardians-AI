/**
 * Headers for the privileged Guardians control plane: API-key management,
 * policy writes, integration writes, settings writes and audit logs.
 *
 * The admin key comes from `NEXT_PUBLIC_GATEWAY_API_KEY` and must match
 * `GATEWAY_API_KEY` in `backend/.env`. Read-only config endpoints stay open.
 */
export function adminHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const adminKey = process.env.NEXT_PUBLIC_GATEWAY_API_KEY;
  return adminKey ? { 'x-api-key': adminKey, ...extra } : extra;
}
