import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const src = dirname(fileURLToPath(import.meta.url))
const read = (path: string) => readFileSync(join(src, path), 'utf8')

const sources = readdirSync(src, { recursive: true, encoding: 'utf8' })
  .filter((name) => /\.tsx?$/.test(name) && !name.includes('.test.') && !name.endsWith('.d.ts'))

/** The file in src that an import names, or undefined for a package. */
function target(from: string, name: string) {
  if (!/^(@\/|\.)/.test(name)) return undefined
  const path = name.startsWith('@/') ? name.slice(2) : relative(src, join(src, dirname(from), name))
  return [path, `${path}.ts`, `${path}.tsx`, `${path}/index.ts`, `${path}/index.tsx`].find((file) => sources.includes(file))
}

test('the site uses every one of its files', () => {
  const used = new Set(['main.tsx'])
  for (const file of used) {
    for (const [, name] of read(file).matchAll(/(?:from|import)\s*\(?\s*['"]([^'"]+)['"]/g)) {
      const next = target(file, name)
      if (next) used.add(next)
    }
  }
  assert.ok(used.size > 50)
  assert.deepEqual(sources.filter((file) => !used.has(file)), [])
})

test('no file holds invented predictions, history or reports', () => {
  assert.deepEqual(sources.filter((file) => /mock/i.test(file) || /lib\/mock/.test(read(file))), [])
})

test('the invented notifications and their unread mark are gone', () => {
  assert.ok(!existsSync(join(src, 'pages/dashboard/NotificationsPage.tsx')))
  assert.deepEqual(sources.filter((file) => /ROUTES\.NOTIFICATIONS|notifications:view/.test(read(file))), [])
})

test('a page that still shows sample data says so', () => {
  for (const page of ['admin/AdminAuditLogsPage', 'dashboard/SavedCasesPage', 'dashboard/FavoritesPage']) {
    assert.match(read(`pages/${page}.tsx`), /<DemoDataBanner feature=/, page)
  }
})
