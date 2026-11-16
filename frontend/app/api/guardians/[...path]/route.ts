import { NextRequest, NextResponse } from 'next/server';

/**
 * Server-side proxy for the Guardians control plane.
 *
 * The browser never sees the admin key: it authenticates with its Supabase
 * session, this handler verifies that token, then forwards the call to FastAPI
 * with `GATEWAY_API_KEY` attached. Keeping the key here also means the proxy,
 * not the browser, decides who may reach `/v1/keys`, audit logs and the writes.
 */

const API_BASE = (
  process.env.GUARDIANS_API_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  'http://127.0.0.1:8000'
).replace(/\/+$/, '');

const ADMIN_KEY = process.env.GATEWAY_API_KEY;
const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL;
const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

async function operatorIsSignedIn(request: NextRequest): Promise<boolean> {
  const token = request.headers.get('authorization')?.replace(/^Bearer\s+/i, '');
  if (!token || !SUPABASE_URL || !SUPABASE_ANON_KEY) return false;

  try {
    const res = await fetch(`${SUPABASE_URL}/auth/v1/user`, {
      headers: { apikey: SUPABASE_ANON_KEY, Authorization: `Bearer ${token}` },
      cache: 'no-store',
    });
    return res.ok;
  } catch {
    return false;
  }
}

async function forward(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  if (!(await operatorIsSignedIn(request))) {
    return NextResponse.json(
      { detail: 'Operator session required.' },
      { status: 401 },
    );
  }

  if (!ADMIN_KEY) {
    return NextResponse.json(
      { detail: 'Gateway admin key is not configured on the console.' },
      { status: 500 },
    );
  }

  const { path } = await context.params;
  const trailingSlash = request.nextUrl.pathname.endsWith('/') ? '/' : '';
  const target = `${API_BASE}/${path.join('/')}${trailingSlash}${request.nextUrl.search}`;
  const body = request.method === 'GET' || request.method === 'HEAD' ? undefined : await request.text();

  try {
    const upstream = await fetch(target, {
      method: request.method,
      headers: {
        'x-api-key': ADMIN_KEY,
        ...(body ? { 'Content-Type': request.headers.get('content-type') ?? 'application/json' } : {}),
      },
      body,
      cache: 'no-store',
    });

    return new NextResponse(await upstream.text(), {
      status: upstream.status,
      headers: { 'Content-Type': upstream.headers.get('content-type') ?? 'application/json' },
    });
  } catch {
    return NextResponse.json(
      { detail: `Guardians gateway unreachable at ${API_BASE}.` },
      { status: 502 },
    );
  }
}

export const GET = forward;
export const POST = forward;
export const PATCH = forward;
export const DELETE = forward;