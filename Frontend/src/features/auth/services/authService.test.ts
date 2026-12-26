import test, { after, before, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { createServer, type ViteDevServer } from 'vite';

// A failed sign-in must never leave a session behind. These tests run the real
// service and request code. Only the server's answer is replaced.

type Reply = { status: number; data: unknown } | 'unreachable' | 'timeout';

const stored = new Map<string, string>();
Object.assign(globalThis, {
  localStorage: {
    getItem: (key: string) => stored.get(key) ?? null,
    setItem: (key: string, value: string) => void stored.set(key, value),
    removeItem: (key: string) => void stored.delete(key),
  },
  window: { location: { pathname: '/login', href: '' } },
});

let vite: ViteDevServer;
let authService: typeof import('./authService').authService;
let reply: Reply;

before(async () => {
  vite = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    appType: 'custom',
    logLevel: 'error',
  });
  const { default: axios } = await vite.ssrLoadModule('axios');
  const { axiosInstance } = await vite.ssrLoadModule('/src/api/index.ts');
  axiosInstance.defaults.adapter = async (config: unknown) => {
    if (reply === 'unreachable') throw new axios.AxiosError('Network Error', 'ERR_NETWORK', config);
    if (reply === 'timeout') throw new axios.AxiosError('timeout', 'ECONNABORTED', config);
    const response = { ...reply, statusText: '', headers: {}, config };
    if (reply.status < 400) return response;
    throw new axios.AxiosError('failed', 'ERR_BAD_RESPONSE', config, null, response);
  };
  ({ authService } = await vite.ssrLoadModule('/src/features/auth/services/authService.ts'));
});

after(() => vite.close());
beforeEach(() => stored.clear());

const refused = (status: number): Reply => ({
  status,
  data: { success: false, message: 'refused', data: null, errors: null },
});

const FAILURES: Record<string, Reply> = {
  'wrong password (401)': refused(401),
  'account switched off (403)': refused(403),
  'too many attempts (429)': refused(429),
  'server error (500)': refused(500),
  'server unavailable (503)': refused(503),
  'error page instead of JSON (502)': { status: 502, data: '<html>Bad gateway</html>' },
  'success status without data': { status: 200, data: { success: false, message: 'no', data: null } },
  'server unreachable': 'unreachable',
  'server too slow': 'timeout',
};

// The last account is unknown to the server. Its password once opened a session for any address.
const ACCOUNTS = [
  { email: 'recruiter@gmail.com', password: 'wrong' },
  { email: 'dev@gmail.com', password: 'wrong' },
  { email: 'stranger@example.org', password: 'Password@123' },
];

for (const [name, answer] of Object.entries(FAILURES)) {
  for (const account of ACCOUNTS) {
    test(`Sign-in: ${name} leaves no session for ${account.email}`, async () => {
      reply = answer;
      await assert.rejects(authService.login(account));
      assert.deepEqual([...stored.keys()], []);
    });
  }
}

test('Session check: a stored fake admin is ignored and the server decides', async () => {
  stored.set('oncovision_demo_user', JSON.stringify({ email: 'recruiter@gmail.com', role: 'admin' }));
  reply = { status: 200, data: { success: true, data: { user: { role: 'user' } } } };
  assert.equal((await authService.getMe()).role, 'user');

  reply = 'unreachable';
  await assert.rejects(authService.getMe());
});

test('Sign-in: a real answer from the server still opens a session', async () => {
  const user = { email: 'recruiter@gmail.com', role: 'admin' };
  reply = { status: 200, data: { success: true, data: { user, access_token: 'a', refresh_token: 'r' } } };
  assert.deepEqual((await authService.login(ACCOUNTS[0])).user, user);
  assert.deepEqual([...stored.values()], ['a', 'r']);
});

test('Sign out of all devices: a failure is reported and the session stays', async () => {
  for (const answer of [refused(500), 'unreachable'] as Reply[]) {
    stored.clear();
    reply = { status: 200, data: { success: true, data: { user: {}, access_token: 'a', refresh_token: 'r' } } };
    await authService.login({ email: 'person@example.org', password: 'right' });
    const before = [...stored];
    assert.ok(before.length > 0);

    reply = answer;
    await assert.rejects(authService.logoutAll());
    assert.deepEqual([...stored], before);
  }
});

test('Sign out of all devices: a success ends the session here too', async () => {
  reply = { status: 200, data: { success: true, data: { user: {}, access_token: 'a', refresh_token: 'r' } } };
  await authService.login({ email: 'person@example.org', password: 'right' });
  await authService.logoutAll();
  assert.deepEqual([...stored], []);
});
