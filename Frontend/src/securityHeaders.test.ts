import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

// The browser blocks every request to an address that the policy does not name.
// A new server address without a new policy would break the whole website.
test('the security policy on Netlify allows the server the website uses', () => {
  const settings = readFileSync(new URL('../../netlify.toml', import.meta.url), 'utf8');
  const server = new URL(settings.match(/VITE_API_URL = "(.+)"/)![1]).origin;
  const policy = settings.match(/Content-Security-Policy = "(.+)"/)?.[1] ?? '';
  const connect = policy.split('; ').find((rule) => rule.startsWith('connect-src ')) ?? '';
  assert.ok(connect.split(' ').includes(server), `connect-src must name ${server}`);
});
