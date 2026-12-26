import test, { after, before } from 'node:test';
import assert from 'node:assert/strict';
import { createServer, type ViteDevServer } from 'vite';
import type { ChatStreamCallbacks } from '@/types';

// When the assistant fails, the person must see an error and never an answer
// written in the website. These tests run the real service. Only the server's
// reply is replaced.

const stored = new Map<string, string>();
Object.assign(globalThis, {
  localStorage: {
    getItem: (key: string) => stored.get(key) ?? null,
    setItem: (key: string, value: string) => void stored.set(key, value),
    removeItem: (key: string) => void stored.delete(key),
  },
  window: { location: { pathname: '/dashboard/chat', href: '' } },
});

let vite: ViteDevServer;
let chat: typeof import('./chatService');

before(async () => {
  vite = await createServer({
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    appType: 'custom',
    logLevel: 'error',
  });
  chat = (await vite.ssrLoadModule('/src/api/services/chatService.ts')) as typeof chat;
});

after(() => vite.close());

const event = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
const PART = event('delta', { text: 'Half an answer' });
const DONE = event('done', { conversation_id: 'c1', message_id: 'm1', is_grounded: true, citations: [] });

const stream = (text: string, breaks = false) => {
  let sent = false;
  return new Response(
    new ReadableStream({
      pull(controller) {
        if (!sent) {
          sent = true;
          controller.enqueue(new TextEncoder().encode(text));
        } else if (breaks) controller.error(new TypeError('network error'));
        else controller.close();
      },
    }),
  );
};
const refused = (status: number) => () => new Response('{"detail":"refused"}', { status });
const unreachable = () => {
  throw new TypeError('Failed to fetch');
};

// Each question used to have its own scripted answer.
const QUESTIONS = {
  lung: 'What are the features of lung adenocarcinoma?',
  colon: 'What are the features of colon adenocarcinoma?',
  squamous: 'What are the features of squamous cell carcinoma?',
  Bengali: 'কোলন ক্যান্সারের লক্ষণ কি?',
  developer: 'Who developed OncoVision?',
};

async function ask(kind: 'knowledge' | 'prediction', message: string, reply: () => Response, token = 'token') {
  stored.clear();
  if (token) stored.set('oncovision_access_token', token);
  globalThis.fetch = async () => reply();
  const seen = { text: '', done: 0, errors: [] as { error_type: string; message: string }[] };
  const callbacks = {
    onDelta: (text) => void (seen.text += text),
    onDone: () => void (seen.done += 1),
    onError: (error) => void seen.errors.push(error as (typeof seen.errors)[number]),
  } satisfies ChatStreamCallbacks;
  if (kind === 'knowledge') await chat.streamKnowledgeChat({ message }, callbacks);
  else await chat.streamPredictionChat('case-1', { message }, callbacks);
  return seen;
}

function assertOnlyAnError(seen: Awaited<ReturnType<typeof ask>>, type: string) {
  assert.equal(seen.text, '');
  assert.equal(seen.done, 0);
  assert.deepEqual(seen.errors.map((error) => error.error_type), [type]);
  assert.ok(seen.errors[0].message);
}

for (const [topic, question] of Object.entries(QUESTIONS)) {
  test(`${topic} question, server error (500): error only`, async () =>
    assertOnlyAnError(await ask('knowledge', question, refused(500)), 'server_error'));
  test(`${topic} question, server unreachable: error only`, async () =>
    assertOnlyAnError(await ask('knowledge', question, unreachable), 'network_error'));
}

for (const status of [502, 503, 504]) {
  test(`server error (${status}): error only`, async () =>
    assertOnlyAnError(await ask('knowledge', QUESTIONS.lung, refused(status)), 'server_error'));
}

test('not signed in: error only', async () =>
  assertOnlyAnError(await ask('knowledge', QUESTIONS.lung, refused(401), ''), 'unauthorized'));

test('chat about a case, server error: error only', async () =>
  assertOnlyAnError(await ask('prediction', QUESTIONS.lung, refused(500)), 'server_error'));

test('chat about a case, server unreachable: error only', async () =>
  assertOnlyAnError(await ask('prediction', QUESTIONS.lung, unreachable), 'network_error'));

for (const [how, breaks] of [['breaks', true], ['ends early', false]] as const) {
  test(`connection ${how} during an answer: nothing is added, and an error follows`, async () => {
    const seen = await ask('knowledge', QUESTIONS.lung, () => stream(PART, breaks));
    assert.equal(seen.text, 'Half an answer');
    assert.equal(seen.done, 0);
    assert.deepEqual(seen.errors.map((error) => error.error_type), ['stream_interrupted']);
  });
}

test('an error sent by the server is passed on once', async () =>
  assertOnlyAnError(
    await ask('knowledge', QUESTIONS.lung, () => stream(event('error', { error_type: 'generation_timeout', message: 'Too slow' }))),
    'generation_timeout',
  ));

test('a complete answer from the server is shown without an error', async () => {
  const seen = await ask('knowledge', QUESTIONS.lung, () => stream(PART + DONE));
  assert.deepEqual(seen, { text: 'Half an answer', done: 1, errors: [] });
});
