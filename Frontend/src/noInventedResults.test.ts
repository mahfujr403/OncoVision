import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const page = (name: string) => readFileSync(new URL(`./pages/${name}`, import.meta.url), 'utf8')

test('the evaluation page shows no result', () => {
  const text = page('dashboard/BenchmarkPage.tsx')
  assert.doesNotMatch(text, /0\.\d+|\d+(\.\d+)?\s*(%|ms)|HIPAA|ViT-B16|Rank/i)
  assert.match(text, /No accuracy figure is given/)
})

test('the example on the front page shows no result', () => {
  const text = page('landing/LandingPage.tsx')
  assert.doesNotMatch(text, />\s*\d+(\.\d+)?%|\d of \d models agreed|Sample Histopathology Finding/)
  assert.match(text, /Example of a result/)
})

test('no menu calls the evaluation page a benchmark', () => {
  for (const name of ['components/navigation/Sidebar.tsx', 'components/navigation/Breadcrumb.tsx', 'pages/dashboard/DashboardPage.tsx']) {
    const text = readFileSync(new URL(`./${name}`, import.meta.url), 'utf8')
    assert.doesNotMatch(text, /"Benchmark"|Clinical Benchmark|Run benchmark/, name)
  }
})
