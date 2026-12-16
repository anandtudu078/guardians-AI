import { NextRequest, NextResponse } from 'next/server';

/**
 * Server-side proxy for the Guardians control plane.
 *
 * The browser never sees the admin key: it authenticates with its Supabase
 * session, this handler verifies that token and authorizes the operator, then
 * forwards the call to FastAPI with `GATEWAY_API_KEY` attached.
 *
 * Authorization is fail-closed. A valid Supabase session is not enough: the
 * user's email must appear in OPERATOR_EMAILS, or the server-controlled
 * `app_metadata.role` must equal OPERATOR_ROLE. Never trust `user_metadata`
 * here, because users can edit it themselves.
 */

const API_BASE = (
  process.env.GUARDIANS_API_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  'http://127.0.0.1:8000'
).replace(/\/+$/, '');

const ADMIN_KEY = process.env.GATEWAY_API_KEY;
const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL;
const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
const OPERATOR_ROLE = process.env.OPERATOR_ROLE ?? 'operator';

const OPERATOR_EMAILS = new Set(
  (process.env.OPERATOR_EMAILS ?? '')
    .split(',')
    .map((email) => email.trim().toLowerCase())
    .filter(Boolean),
);

type OperatorAuth = 'authorized' | 'unauthenticated' | 'forbidden';

async function authorizeOperator(request: NextRequest): Promise<OperatorAuth> {
  const token = request.headers.get('authorization')?.replace(/^Bearer\s+/i, '');
  if (!token || !SUPABASE_URL || !SUPABASE_ANON_KEY) return 'unauthenticated';

  try {
    const res = await fetch(`${SUPABASE_URL}/auth/v1/user`, {
      headers: { apikey: SUPABASE_ANON_KEY, Authorization: `Bearer ${token}` },
      cache: 'no-store',
    });
    if (!res.ok) return 'unauthenticated';

    const user = await res.json();
    const role = user?.app_metadata?.role;
    if (typeof role === 'string' && role === OPERATOR_ROLE) return 'authorized';

    const email = typeof user?.email === 'string' ? user.email.toLowerCase() : '';
    if (email && OPERATOR_EMAILS.has(email)) return 'authorized';

    return 'forbidden';
  } catch {
    return 'unauthenticated';
  }
}

async function forward(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const auth = await authorizeOperator(request);

  if (auth === 'unauthenticated') {
    return NextResponse.json(
      { detail: 'Operator session required.' },
      { status: 401 },
    );
  }

  if (auth === 'forbidden') {
    return NextResponse.json(
      { detail: 'Operator is not authorized for this workspace.' },
      { status: 403 },
    );
  }

  if (!ADMIN_KEY) {
    return NextResponse.json(
      { detail: 'Gateway admin key is not configured on the console.' },
      { status: 500 },
    );
  }

  const { path } = await context.params;
  if (path.some((segment) => segment === '..' || segment === '.')) {
    return NextResponse.json(
      { detail: 'Invalid request path.' },
      { status: 400 },
    );
  }
  const trailingSlash = request.nextUrl.pathname.endsWith('/') ? '/' : '';
  // Next.js hands us decoded segments; re-encode so a segment cannot add
  // slashes or change the upstream path.
  const encodedPath = path.map((segment) => encodeURIComponent(segment)).join('/');
  const target = `${API_BASE}/${encodedPath}${trailingSlash}${request.nextUrl.search}`;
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