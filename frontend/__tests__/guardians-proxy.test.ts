import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { NextRequest } from 'next/server';

/**
 * The console's proxy is the only component standing between the public
 * internet and the gateway's admin key, so every authorization branch is
 * pinned here: missing session, invalid session, signed-in non-operator,
 * allowlisted email, app_metadata role, missing admin key, and an unreachable
 * gateway. The module reads process.env at import time, so each test stubs the
 * environment and re-imports it.
 */

const BASE_ENV: Record<string, string> = {
  NEXT_PUBLIC_SUPABASE_URL: 'https://project.supabase.co',
  NEXT_PUBLIC_SUPABASE_ANON_KEY: 'anon-key',
  GUARDIANS_API_URL: 'https://gateway.test',
  GATEWAY_API_KEY: 'admin-secret',
  OPERATOR_EMAILS: 'ops@example.com, second@example.com',
  OPERATOR_ROLE: 'operator',
};

type RequestOptions = {
  method?: string;
  token?: string;
  body?: string;
  path?: string[];
  search?: string;
  trailingSlash?: boolean;
};

function makeRequest({
  method = 'GET',
  token,
  body,
  path = ['v1', 'keys'],
  search = '',
  trailingSlash = false,
}: RequestOptions = {}): NextRequest {
  const pathname = `/api/guardians/${path.join('/')}${trailingSlash ? '/' : ''}`;
  return {
    method,
    headers: new Headers(token ? { authorization: `Bearer ${token}` } : {}),
    nextUrl: { pathname, search },
    text: async () => body ?? '',
  } as unknown as NextRequest;
}

function makeContext(path: string[]) {
  return { params: Promise.resolve({ path }) };
}

async function loadRoute(overrides: Record<string, string> = {}) {
  vi.resetModules();
  for (const [key, value] of Object.entries({ ...BASE_ENV, ...overrides })) {
    vi.stubEnv(key, value);
  }
  return import('../app/api/guardians/[...path]/route');
}

type FetchMockOptions = {
  user?: Record<string, unknown> | null;
  userStatus?: number;
  upstreamStatus?: number;
  upstreamBody?: string;
  upstreamThrows?: boolean;
};

function installFetchMock(options: FetchMockOptions = {}) {
  const {
    user = { email: 'ops@example.com' },
    userStatus = 200,
    upstreamStatus = 200,
    upstreamBody = '{"ok":true}',
    upstreamThrows = false,
  } = options;

  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input.toString();

    if (url.includes('/auth/v1/user')) {
      return new Response(JSON.stringify(user), {
        status: userStatus,
        headers: { 'content-type': 'application/json' },
      });
    }

    if (upstreamThrows) throw new Error('connect ECONNREFUSED');

    return new Response(upstreamBody, {
      status: upstreamStatus,
      headers: { 'content-type': 'application/json' },
    });
  });

  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

function upstreamCall(fetchMock: ReturnType<typeof vi.fn>) {
  const call = fetchMock.mock.calls.find(
    ([input]) => !input.toString().includes('/auth/v1/user'),
  );
  if (!call) throw new Error('the gateway was never called');
  return { url: call[0].toString(), init: call[1] as RequestInit };
}

beforeEach(() => {
  vi.unstubAllEnvs();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe('guardians proxy authorization', () => {
  it('rejects a request with no session token', async () => {
    const fetchMock = installFetchMock();
    const route = await loadRoute();

    const res = await route.GET(makeRequest(), makeContext(['v1', 'keys']));

    expect(res.status).toBe(401);
    expect(await res.json()).toEqual({ detail: 'Operator session required.' });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('rejects a token Supabase does not recognize', async () => {
    const fetchMock = installFetchMock({ userStatus: 401 });
    const route = await loadRoute();

    const res = await route.GET(makeRequest({ token: 'expired' }), makeContext(['v1', 'keys']));

    expect(res.status).toBe(401);
    // Only the /auth/v1/user check; the gateway must never see this request.
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('forbids a signed-in user who is not an operator', async () => {
    const fetchMock = installFetchMock({ user: { email: 'stranger@example.com' } });
    const route = await loadRoute();

    const res = await route.GET(makeRequest({ token: 'valid' }), makeContext(['v1', 'keys']));

    expect(res.status).toBe(403);
    expect(await res.json()).toEqual({
      detail: 'Operator is not authorized for this workspace.',
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('ignores user_metadata, which the user can edit themselves', async () => {
    installFetchMock({
      user: { email: 'stranger@example.com', user_metadata: { role: 'operator' } },
    });
    const route = await loadRoute();

    const res = await route.GET(makeRequest({ token: 'valid' }), makeContext(['v1', 'keys']));

    expect(res.status).toBe(403);
  });

  it('authorizes an allowlisted operator and forwards with the admin key', async () => {
    const fetchMock = installFetchMock({ upstreamBody: '{"keys":[]}' });
    const route = await loadRoute();

    const res = await route.GET(makeRequest({ token: 'valid' }), makeContext(['v1', 'keys']));

    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ keys: [] });

    const { url, init } = upstreamCall(fetchMock);
    expect(url).toBe('https://gateway.test/v1/keys');
    expect(init.method).toBe('GET');
    expect((init.headers as Record<string, string>)['x-api-key']).toBe('admin-secret');
    expect((init.headers as Record<string, string>).authorization).toBeUndefined();
  });

  it('matches allowlisted emails case-insensitively and tolerates spaces', async () => {
    installFetchMock({ user: { email: 'Second@Example.com' } });
    const route = await loadRoute();

    const res = await route.GET(makeRequest({ token: 'valid' }), makeContext(['v1', 'keys']));

    expect(res.status).toBe(200);
  });

  it('authorizes through app_metadata.role when the email is not allowlisted', async () => {
    installFetchMock({
      user: { email: 'nobody@example.com', app_metadata: { role: 'operator' } },
    });
    const route = await loadRoute();

    const res = await route.GET(makeRequest({ token: 'valid' }), makeContext(['v1', 'keys']));

    expect(res.status).toBe(200);
  });

  it('refuses to forward when the console has no admin key', async () => {
    const fetchMock = installFetchMock();
    const route = await loadRoute({ GATEWAY_API_KEY: '' });

    const res = await route.GET(makeRequest({ token: 'valid' }), makeContext(['v1', 'keys']));

    expect(res.status).toBe(500);
    expect(await res.json()).toEqual({
      detail: 'Gateway admin key is not configured on the console.',
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('reports 502 when the gateway is unreachable', async () => {
    installFetchMock({ upstreamThrows: true });
    const route = await loadRoute();

    const res = await route.GET(makeRequest({ token: 'valid' }), makeContext(['v1', 'keys']));

    expect(res.status).toBe(502);
    expect(await res.json()).toMatchObject({ detail: expect.stringContaining('unreachable') });
  });

  it('encodes path segments before forwarding to the gateway', async () => {
    const fetchMock = installFetchMock();
    const route = await loadRoute();

    const res = await route.GET(
      makeRequest({ token: 'valid', path: ['v1', 'keys', 'a/b'], trailingSlash: true }),
      makeContext(['v1', 'keys', 'a/b']),
    );

    expect(res.status).toBe(200);
    const { url } = upstreamCall(fetchMock);
    expect(url).toBe('https://gateway.test/v1/keys/a%2Fb/');
  });

  it('rejects dot-segment paths instead of forwarding them', async () => {
    const fetchMock = installFetchMock();
    const route = await loadRoute();

    const res = await route.GET(
      makeRequest({ token: 'valid', path: ['v1', '..', 'keys'] }),
      makeContext(['v1', '..', 'keys']),
    );

    expect(res.status).toBe(400);
    expect(await res.json()).toEqual({ detail: 'Invalid request path.' });
    const gatewayCalls = fetchMock.mock.calls.filter(
      ([input]) => !input.toString().includes('/auth/v1/user'),
    );
    expect(gatewayCalls).toHaveLength(0);
  });

  it('preserves method, body, query string, and trailing slash', async () => {
    const fetchMock = installFetchMock({ upstreamStatus: 201, upstreamBody: '{"id":"shopify"}' });
    const route = await loadRoute();

    const res = await route.POST(
      makeRequest({
        method: 'POST',
        token: 'valid',
        body: '{"name":"Shopify"}',
        path: ['v1', 'integrations', 'shopify'],
        search: '?dry_run=true',
        trailingSlash: true,
      }),
      makeContext(['v1', 'integrations', 'shopify']),
    );

    expect(res.status).toBe(201);
    const { url, init } = upstreamCall(fetchMock);
    expect(url).toBe('https://gateway.test/v1/integrations/shopify/?dry_run=true');
    expect(init.method).toBe('POST');
    expect(init.body).toBe('{"name":"Shopify"}');
  });
});
