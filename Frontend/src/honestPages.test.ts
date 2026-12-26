import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8')

test('a normal user does not ask for the admin-only model status', () => {
  const dashboard = read('./pages/dashboard/DashboardPage.tsx')

  assert.match(dashboard, /useMonitoring\(\{ enabled: isAdmin \}\)/)
  assert.match(dashboard, /\{isAdmin && \(\s*<ModelStatus/)
  assert.match(read('./hooks/queries/useMonitoring.ts'), /enabled: options\?\.enabled \?\? true/)
})

test('the analytics page tells the demo admin that the figures are from demo accounts', () => {
  const analytics = read('./pages/admin/AdminAnalyticsPage.tsx')

  assert.match(analytics, /user\?\.is_demo \? 'Demo and sample accounts only' : 'All users, including admins'/)
  assert.doesNotMatch(analytics, /Production Telemetry|production-derived/)
})

test('the system page names an address that exists, and does not call a model name a process', () => {
  const health = read('./pages/admin/AdminSystemHealthPage.tsx')

  assert.doesNotMatch(health, /monitoring\/status|daemon/i)
})

for (const page of ['auth/ForgotPasswordPage', 'dashboard/ChangePasswordPage']) {
  test(`${page} has no form, because the server cannot change a password`, () => {
    const source = read(`./pages/${page}.tsx`)

    assert.doesNotMatch(source, /<form|useForm|send a reset link/)
    assert.match(source, /not available/)
  })
}

test('old reset links open the page that explains the limit', () => {
  assert.match(read('./routes/index.tsx'), /ROUTES\.RESET_PASSWORD\} element=\{<ForgotPasswordPage \/>\}/)
})
