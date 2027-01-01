/**
 * Router Guard 測試：過期 access token 的靜默續期
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { refreshAuthToken } from '@/api/client'

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal()
  // jsdom 下 tests/setup.js 把 window.location 換成純物件，改用 memory history
  return { ...actual, createWebHistory: () => actual.createMemoryHistory() }
})

vi.mock('@/api/client', () => ({
  refreshAuthToken: vi.fn(),
  handleSessionExpired: vi.fn()
}))

vi.mock('@/utils/discreteApi', () => ({
  discreteMessage: { warning: vi.fn() }
}))

vi.mock('@/stores/profile', () => ({
  useProfileStore: () => ({ hasProfile: true, isProfileComplete: true, fetchProfile: vi.fn() })
}))

vi.mock('@/views/Home.vue', () => ({ default: { template: '<div>home</div>' } }))
vi.mock('@/views/Login.vue', () => ({ default: { template: '<div>login</div>' } }))
vi.mock('@/views/Discovery.vue', () => ({ default: { template: '<div>discovery</div>' } }))
vi.mock('@/views/admin/AdminDashboard.vue', () => ({ default: { template: '<div>admin</div>' } }))

function makeToken(expOffsetSeconds, claims = {}) {
  const payload = {
    sub: 'user-1',
    email: 'u@example.com',
    email_verified: true,
    exp: Math.floor(Date.now() / 1000) + expOffsetSeconds,
    ...claims
  }
  const b64 = (obj) =>
    btoa(JSON.stringify(obj)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
  return `${b64({ alg: 'HS256', typ: 'JWT' })}.${b64(payload)}.sig`
}

const EXPIRED_TOKEN = makeToken(-12 * 3600)
const FRESH_TOKEN = makeToken(1800)

/** 模擬 refreshAuthToken 成功時 client.js 的行為：廣播 token-refreshed */
function refreshSucceeds() {
  refreshAuthToken.mockImplementation(async () => {
    window.dispatchEvent(
      new CustomEvent('token-refreshed', { detail: { access_token: FRESH_TOKEN } })
    )
    return { data: { access_token: FRESH_TOKEN } }
  })
}

describe('Router Guard：靜默續期', () => {
  let router
  let userStore

  beforeEach(async () => {
    vi.clearAllMocks()
    vi.resetModules()
    setActivePinia(createPinia())

    localStorage.getItem.mockImplementation((key) =>
      key === 'access_token' ? EXPIRED_TOKEN : null
    )

    router = (await import('@/router')).default
    userStore = (await import('@/stores/user')).useUserStore()
  })

  it('公開頁（首頁）重整時 token 已過期 → 仍會靜默續期，恢復登入後進探索頁', async () => {
    refreshSucceeds()

    await router.push('/')

    expect(refreshAuthToken).toHaveBeenCalledTimes(1)
    expect(userStore.isAuthenticated).toBe(true)
    expect(router.currentRoute.value.path).toBe('/discovery')
  })

  it('受保護頁續期成功 → 放行', async () => {
    refreshSucceeds()

    await router.push('/settings')

    expect(refreshAuthToken).toHaveBeenCalledTimes(1)
    expect(router.currentRoute.value.path).toBe('/settings')
  })

  it('續期回 401 → 清除殘留 token 並導向登入頁', async () => {
    refreshAuthToken.mockRejectedValue({ response: { status: 401 } })

    await router.push('/settings')

    expect(localStorage.removeItem).toHaveBeenCalledWith('access_token')
    expect(router.currentRoute.value.path).toBe('/login')
  })

  it('續期遇網路錯誤（無 response）→ 保留 token 供下次重試，但本次導向登入頁', async () => {
    refreshAuthToken.mockRejectedValue(new Error('Network Error'))

    await router.push('/settings')

    expect(localStorage.removeItem).not.toHaveBeenCalledWith('access_token')
    expect(userStore.accessToken).toBe(EXPIRED_TOKEN)
    expect(router.currentRoute.value.path).toBe('/login')
  })

  it('續期回 5xx → 保留 token', async () => {
    refreshAuthToken.mockRejectedValue({ response: { status: 503 } })

    await router.push('/settings')

    expect(localStorage.removeItem).not.toHaveBeenCalledWith('access_token')
    expect(router.currentRoute.value.path).toBe('/login')
  })

  it('localStorage 沒有 token → 不嘗試續期，受保護頁直接導向登入頁', async () => {
    localStorage.getItem.mockReturnValue(null)
    setActivePinia(createPinia())
    router = (await import('@/router')).default

    await router.push('/settings')

    expect(refreshAuthToken).not.toHaveBeenCalled()
    expect(router.currentRoute.value.path).toBe('/login')
  })
})

describe('Router Guard：首頁、登入、註冊只給未登入者', () => {
  async function routerWithToken(token) {
    vi.clearAllMocks()
    vi.resetModules()
    setActivePinia(createPinia())
    localStorage.getItem.mockImplementation((key) => (key === 'access_token' ? token : null))
    const router = (await import('@/router')).default
    // 對應 App.vue 掛載時的初始化，守衛需要 user 的驗證狀態與管理員身分
    ;(await import('@/stores/user')).useUserStore().initializeFromToken()
    return router
  }

  it.each(['/', '/login', '/register'])('已登入用戶訪問 %s → 探索頁', async (path) => {
    const router = await routerWithToken(FRESH_TOKEN)

    await router.push(path)

    expect(router.currentRoute.value.path).toBe('/discovery')
  })

  it('已登入的管理員訪問首頁 → 管理後台', async () => {
    const router = await routerWithToken(makeToken(1800, { is_admin: true }))

    await router.push('/')

    expect(router.currentRoute.value.path).toBe('/admin')
  })

  it('未登入訪問首頁 → 留在首頁', async () => {
    const router = await routerWithToken(null)

    await router.push('/')

    expect(router.currentRoute.value.path).toBe('/')
  })
})
