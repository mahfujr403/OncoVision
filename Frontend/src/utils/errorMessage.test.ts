import assert from 'node:assert/strict';
import { test } from 'node:test';
import { errorMessage } from './errorMessage.ts';

test('the message of the server is shown', () => {
  // The API client rejects with a plain object, not with an Error
  assert.equal(errorMessage({ message: 'No saved result was found.', statusCode: 404 }, 'Failed'), 'No saved result was found.');
  assert.equal(errorMessage(new Error('Broken'), 'Failed'), 'Broken');
});

test('without a message, the fallback is shown', () => {
  for (const error of [undefined, null, {}, { message: '' }, { message: 5 }]) {
    assert.equal(errorMessage(error, 'Failed'), 'Failed');
  }
});
