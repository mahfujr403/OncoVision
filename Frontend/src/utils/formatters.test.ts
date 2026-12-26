import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { formatConfidence } from './formatters.ts'

test('a confidence from the server is shown as it is, never above 100%', () => {
  const shown = [0, 0.8, 50, 91.2, 99.9977, 100].map(formatConfidence)
  assert.deepEqual(shown, ['0.0%', '0.8%', '50.0%', '91.2%', '99.9%', '100.0%'])
})

test('the comparison page does not multiply a confidence by 100', () => {
  const page = readFileSync(new URL('../pages/dashboard/ComparisonPage.tsx', import.meta.url), 'utf8')
  assert.doesNotMatch(page, /formatPercent\([^)]*confidence\)|confidence\)? \* 100/)
})
