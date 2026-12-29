import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8')

test('search engines get a title, a text and the limits of the prototype', () => {
  const html = read('../index.html')
  const description = html.match(/<meta name="description" content="([^"]+)"/)?.[1] ?? ''
  assert.ok(html.match(/<title>([^<]+)/)![1].length <= 60)
  assert.ok(description.length >= 110 && description.length <= 155, String(description.length))
  assert.match(description, /not clinically validated/)
  assert.ok(html.includes('<link rel="canonical" href="https://oncovision-live.netlify.app/" />'))
})

// Without this file Netlify answers /robots.txt with the web page.
test('robots.txt is a real file', () => {
  assert.match(read('../public/robots.txt'), /^User-agent: \*\nAllow: \/\n$/)
})
