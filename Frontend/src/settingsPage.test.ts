import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'

const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8')
const settings = read('./pages/dashboard/SettingsPage.tsx')

test('no control on a page has an empty action', () => {
  const pages = readdirSync(new URL('./pages/', import.meta.url), { recursive: true, encoding: 'utf8' })
    .filter((name) => name.endsWith('.tsx'))
  assert.ok(pages.length > 20)
  assert.deepEqual(pages.filter((name) => /=\{\(\w*\) => (\{\s*\}|undefined)\}/.test(read(`./pages/${name}`))), [])
})

test('settings has no switch, list or button without an effect', () => {
  assert.doesNotMatch(settings, /<select|<Switch|ToggleSetting|\bdisabled\b/)
})

test('settings offers the theme and both ways to sign out', () => {
  assert.match(settings, /onClick=\{\(\) => setTheme\(/)
  assert.match(settings, /onClick=\{signOut\}/)
  assert.match(settings, /onClick=\{signOutEverywhere\}/)
})

test('signing out everywhere ends only the own session of a shared demo account', () => {
  assert.match(settings, /user\?\.is_demo \? logout\(\) : logoutAll\(\)/)
})

test('settings shows no invented device, address or standard', () => {
  assert.doesNotMatch(settings, /\d+\.\d+\.\d+\.\d+|Telemetry|WCAG|analytics|Web Client|Clinical/i)
})

test('settings says what is not available', () => {
  assert.match(settings, /not available yet/)
})

test('a failed sign-out of all devices shows a message', () => {
  assert.match(settings, /catch \{\s*toast\.error\('Your devices could not be signed out\. /)
})
