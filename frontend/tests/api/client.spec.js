/**
 * API Client 測試
 *
 * 測試 Token 刷新的 Race Condition 修復
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import axios from 'axios'
import { refreshAuthToken, resetRedirectFlag } from '@/api/client'
import { showSessionExpiredMessage } from '@/utils/discreteApi'
import router from '@/router'

// Mock axios
vi.mock('axios', () => {
  return {
    default: {
      create: vi.fn(() => ({
        interceptors: {
          request: { use: vi.fn() },
          response: { use: vi.fn() }
        }
      })),
      post: vi.fn()
    }
  }
})

// Mock discreteApi
vi.mock('@/utils/discreteApi', () => ({
  showSessionExpiredMessage: vi.fn(() => Promise.resolve())
}))

// handleSessionExpired 會動態 import router
vi.mock('@/router', () => ({
  default: { push: vi.fn(), currentRoute: { value: { path: '/discovery' } } }
}))

// 模組載入時 axios.create 已被呼叫，先把 response 攔截器的錯誤處理函式抓出來
// （後續 beforeEach 的 vi.clearAllMocks 會清掉 mock.results）
const responseErrorHandler =
  axios.create.mock.results[0].value.interceptors.response.use.mock.calls[0][1]

describe('Token Refresh Mutex', () => {
  let refreshPromise = null

  beforeEach(() => {
    refreshPromise = null
    vi.clearAllMocks()
  })

  afterEach(() => {
    refreshPromise = null
  })

  /**
   * 模擬 client.js 中的 mutex 邏輯
   */
  const simulateRefreshWithMutex = async () => {
    if (!refreshPromise) {
      refreshPromise = axios
        .post('/api/auth/refresh', {}, { withCredentials: true })
        .finally(() => {
          refreshPromise = null
        })
    }
    return refreshPromise
  }

  it('多個並發刷新請求應該只發送一次 API 請求', async () => {
    // 模擬刷新成功
    axios.post.mockResolvedValueOnce({
      data: { access_token: 'new_token', refresh_token: 'new_refresh' }
    })

    // 同時發送 3 個刷新請求
    const results = await Promise.all([
      simulateRefreshWithMutex(),
      simulateRefreshWithMutex(),
      simulateRefreshWithMutex()
    ])

    // axios.post 應該只被呼叫一次
    expect(axios.post).toHaveBeenCalledTimes(1)

    // 所有請求應該得到相同的結果
    expect(results[0]).toBe(results[1])
    expect(results[1]).toBe(results[2])
  })

  it('刷新完成後應該允許下一次刷新', async () => {
    // 第一次刷新
    axios.post.mockResolvedValueOnce({
      data: { access_token: 'token1', refresh_token: 'refresh1' }
    })

    await simulateRefreshWithMutex()

    // 第二次刷新（應該發送新的請求）
    axios.post.mockResolvedValueOnce({
      data: { access_token: 'token2', refresh_token: 'refresh2' }
    })

    await simulateRefreshWithMutex()

    // axios.post 應該被呼叫兩次
    expect(axios.post).toHaveBeenCalledTimes(2)
  })

  it('刷新失敗時所有等待的請求都應該收到錯誤', async () => {
    // 模擬刷新失敗
    const error = new Error('Refresh failed')
    axios.post.mockRejectedValueOnce(error)

    // 同時發送 3 個刷新請求
    const promises = [
      simulateRefreshWithMutex().catch((e) => e),
      simulateRefreshWithMutex().catch((e) => e),
      simulateRefreshWithMutex().catch((e) => e)
    ]

    const results = await Promise.all(promises)

    // 所有請求應該收到相同的錯誤
    expect(results[0]).toBe(error)
    expect(results[1]).toBe(error)
    expect(results[2]).toBe(error)

    // axios.post 應該只被呼叫一次
    expect(axios.post).toHaveBeenCalledTimes(1)
  })
})

describe('refreshAuthToken', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('並發呼叫只發送一次刷新請求，並只將 access token 存入 localStorage', async () => {
    axios.post.mockResolvedValueOnce({ data: { access_token: 'new_access' } })

    await Promise.all([refreshAuthToken(), refreshAuthToken(), refreshAuthToken()])

    expect(axios.post).toHaveBeenCalledTimes(1)
    expect(axios.post).toHaveBeenCalledWith('/api/auth/refresh', {}, { withCredentials: true })
    expect(localStorage.setItem).toHaveBeenCalledWith('access_token', 'new_access')
    // refresh token 僅存於 HttpOnly Cookie，不寫入 localStorage
    expect(localStorage.setItem).not.toHaveBeenCalledWith('refresh_token', expect.anything())
  })

  it('刷新成功應廣播 token-refreshed 事件同步 Pinia Store', async () => {
    axios.post.mockResolvedValueOnce({ data: { access_token: 'evt_token' } })
    const handler = vi.fn()
    window.addEventListener('token-refreshed', handler)

    await refreshAuthToken()

    expect(handler).toHaveBeenCalledTimes(1)
    expect(handler.mock.calls[0][0].detail).toEqual({ access_token: 'evt_token' })

    window.removeEventListener('token-refreshed', handler)
  })

  it('其他分頁已經刷新過：直接採用新 token，不再用被輪換掉的 refresh token 去換', async () => {
    const payload = btoa(JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 1800 }))
    const tokenFromOtherTab = `header.${payload}.signature`
    // 第一次讀到舊 token（進入刷新時），第二次讀到別的分頁寫入的新 token（拿到鎖之後）
    localStorage.getItem.mockReturnValueOnce('stale_token').mockReturnValueOnce(tokenFromOtherTab)
    const handler = vi.fn()
    window.addEventListener('token-refreshed', handler)

    const response = await refreshAuthToken()

    expect(axios.post).not.toHaveBeenCalled()
    expect(response.data.access_token).toBe(tokenFromOtherTab)
    expect(handler.mock.calls[0][0].detail).toEqual({ access_token: tokenFromOtherTab })

    window.removeEventListener('token-refreshed', handler)
  })

  it('有 Web Locks API 時以跨分頁鎖包住刷新', async () => {
    const request = vi.fn((_name, callback) => callback())
    const originalNavigator = globalThis.navigator
    vi.stubGlobal('navigator', { locks: { request } })
    axios.post.mockResolvedValueOnce({ data: { access_token: 'locked_refresh' } })

    await refreshAuthToken()

    expect(request).toHaveBeenCalledWith('mergemeet-auth-refresh', expect.any(Function))
    expect(axios.post).toHaveBeenCalledTimes(1)
    vi.stubGlobal('navigator', originalNavigator)
  })

  it('刷新失敗應拋出錯誤且不寫入 localStorage', async () => {
    const error = new Error('Refresh failed')
    axios.post.mockRejectedValueOnce(error)

    await expect(refreshAuthToken()).rejects.toThrow('Refresh failed')
    expect(localStorage.setItem).not.toHaveBeenCalled()
  })
})

describe('Response 攔截器：401 後刷新失敗的處理', () => {
  const unauthorized = (url = '/api/profile') => ({
    config: { url },
    response: { status: 401 }
  })

  beforeEach(() => {
    vi.clearAllMocks()
    resetRedirectFlag()
  })

  it('刷新回 401 → 視為 Session 過期，顯示提示並跳轉', async () => {
    const refreshError = { response: { status: 401 } }
    axios.post.mockRejectedValueOnce(refreshError)

    await expect(responseErrorHandler(unauthorized())).rejects.toBe(refreshError)

    expect(showSessionExpiredMessage).toHaveBeenCalledTimes(1)
  })

  it('刷新遇網路錯誤 → 不視為 Session 過期，不跳轉，只回報錯誤', async () => {
    const refreshError = new Error('Network Error')
    axios.post.mockRejectedValueOnce(refreshError)

    await expect(responseErrorHandler(unauthorized())).rejects.toBe(refreshError)

    expect(showSessionExpiredMessage).not.toHaveBeenCalled()
  })

  it('刷新回 5xx → 不視為 Session 過期', async () => {
    const refreshError = { response: { status: 502 } }
    axios.post.mockRejectedValueOnce(refreshError)

    await expect(responseErrorHandler(unauthorized())).rejects.toBe(refreshError)

    expect(showSessionExpiredMessage).not.toHaveBeenCalled()
  })
})

describe('Response 攔截器：Email 未驗證', () => {
  const forbidden = (detail) => ({
    config: { url: '/api/discovery/browse' },
    response: { status: 403, data: { detail } }
  })

  beforeEach(() => {
    vi.clearAllMocks()
    router.currentRoute.value.path = '/discovery'
  })

  it('後端回 EMAIL_NOT_VERIFIED → 導向驗證頁', async () => {
    const error = forbidden({ code: 'EMAIL_NOT_VERIFIED', message: '請先完成 Email 驗證' })

    await expect(responseErrorHandler(error)).rejects.toBe(error)

    expect(router.push).toHaveBeenCalledWith('/verify-email')
  })

  it('已經在驗證頁就不重複導向', async () => {
    router.currentRoute.value.path = '/verify-email'
    const error = forbidden({ code: 'EMAIL_NOT_VERIFIED', message: '請先完成 Email 驗證' })

    await expect(responseErrorHandler(error)).rejects.toBe(error)

    expect(router.push).not.toHaveBeenCalled()
  })

  it('其他 403（如權限不足）不導向驗證頁', async () => {
    const error = forbidden('需要管理員權限')

    await expect(responseErrorHandler(error)).rejects.toBe(error)

    expect(router.push).not.toHaveBeenCalled()
  })
})
