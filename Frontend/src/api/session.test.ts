import test, { after, before, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { createServer, type ViteDevServer } from 'vite';

// Renewing a session ends the old one on the server, so every request must
// move on to the new token. These tests run the real request code against a
// small stand-in for the server that knows one open session at a time.

const stored = new Map<string, string>();
const page = { location: { pathname: '/dashboard', href: '' } };
Object.assign(globalThis, {
  localStorage: {
    getItem: (key: string) => stored.get(key) ?? null,
    setItem: (key: string, value: string) => void stored.set(key, value),
    removeItem: (key: string) => void stored.delete(key),
  },
  window: page,
});

const ACCESS = 'oncovision_access_token';
const REFRESH = 'oncovision_refresh_token';
const pause = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

let vite: ViteDevServer;
let api: typeof import('./index');
let chat: typeof import('./services/chatService');

let open = 1;
let renewals = 0;
let duringRenewal: () => void | Promise<void>;
const store = (session: number) => {
  stored.set(ACCESS, `access-${session}`);
  stored.set(REFRESH, `refresh-${session}`);
};

before(async () => {
  vite = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    appType: 'custom',
    logLevel: 'error',
  });
  const { default: axios } = await vite.ssrLoadModule('axios');
  axios.defaults.adapter = async (config: any) => {
    const answer = (status: number, data: unknown) => {
      const response = { status, statusText: '', headers: {}, config, data };
      if (status < 400) return response;
      throw new axios.AxiosError('refused', 'ERR_BAD_REQUEST', config, null, response);
    };
    if (config.url === '/auth/refresh') {
      renewals += 1;
      const allowed = JSON.parse(config.data).refresh_token === `refresh-${open}`;
      if (allowed) open += 1;
      const session = open;
      await duringRenewal();
      if (!allowed) return answer(401, {});
      return answer(200, { success: true, data: { access_token: `access-${session}`, refresh_token: `refresh-${session}` } });
    }
    const allowed = config.headers.Authorization === `Bearer access-${open}`;
    await pause(config.params?.delay ?? 0);
    return allowed ? answer(200, 'ok') : answer(401, {});
  };
  api = (await vite.ssrLoadModule('/src/api/index.ts')) as typeof api;
  chat = (await vite.ssrLoadModule('/src/api/services/chatService.ts')) as typeof chat;
});

after(() => vite.close());

// The server has moved on to session 1, and the page still holds session 0.
beforeEach(() => {
  stored.clear();
  page.location.href = '';
  open = 1;
  renewals = 0;
  duringRenewal = () => pause(5);
  stored.set(ACCESS, 'access-0');
  stored.set(REFRESH, 'refresh-1');
});

const get = (delay = 0) => api.axiosInstance.get('/anything', { params: { delay } }).then((r) => r.data);

async function ask() {
  const seen = { asked: 0, text: '', done: 0, errors: [] as string[] };
  globalThis.fetch = async (_url, options) => {
    seen.asked += 1;
    const token = (options?.headers as Record<string, string>).Authorization;
    if (token !== `Bearer access-${open}`) return new Response('{}', { status: 401 });
    return new Response(
      'event: delta\ndata: {"text":"Hello"}\n\nevent: done\ndata: {"conversation_id":"c","message_id":"m"}\n\n',
    );
  };
  await chat.streamKnowledgeChat({ message: 'Hi' }, {
    onDelta: (text) => void (seen.text += text),
    onDone: () => void (seen.done += 1),
    onError: (error) => void seen.errors.push(error.error_type),
  });
  return seen;
}

test('chat renews an expired session and answers', async () => {
  assert.deepEqual(await ask(), { asked: 2, text: 'Hello', done: 1, errors: [] });
  assert.equal(renewals, 1);
  assert.deepEqual([...stored.values()], ['access-2', 'refresh-2']);
});

test('chat asks for a new sign-in when the session has ended', async () => {
  stored.set(REFRESH, 'refresh-0');
  assert.deepEqual(await ask(), { asked: 1, text: '', done: 0, errors: ['unauthorized'] });
});

test('chat and other requests share one renewal', async () => {
  const [seen, data] = await Promise.all([ask(), get()]);
  assert.equal(seen.text, 'Hello');
  assert.equal(data, 'ok');
  assert.equal(renewals, 1);
});

test('a refusal that arrives after the renewal does not renew again', async () => {
  // A second renewal would end the session that the other requests now use.
  assert.deepEqual(await Promise.all([get(), get(20), get(40)]), ['ok', 'ok', 'ok']);
  assert.equal(renewals, 1);
});

test('signing out during a renewal does not bring the session back', async () => {
  duringRenewal = () => stored.clear();
  await assert.rejects(get());
  assert.deepEqual([...stored.keys()], []);
});

test('a renewal by another tab is used instead of signing out', async () => {
  duringRenewal = () => store(open);
  stored.set(REFRESH, 'refresh-0');
  assert.equal(await get(), 'ok');
  assert.equal(page.location.href, '');
});

test('a session that has ended leads to the sign-in page', async () => {
  stored.set(REFRESH, 'refresh-0');
  await assert.rejects(get());
  assert.deepEqual([...stored.keys()], []);
  assert.equal(page.location.href, '/login');
});
