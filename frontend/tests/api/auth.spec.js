/**
 * 登入 API 的錯誤解析
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { authAPI } from '@/api/auth'
import apiClient from '@/api/client'

vi.mock('@/api/client', () => ({
  default: { post: vi.fn() }
}))

const rejectWith = (status, detail, headers = {}) =>
  apiClient.post.mockRejectedValueOnce({ response: { status, data: { detail }, headers } })

describe('authAPI.login 錯誤解析', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('帳號鎖定：429 且帶鎖定秒數', async () => {
    rejectWith(429, '登入嘗試次數過多，帳號已暫時鎖定', { 'x-lockout-seconds': '900' })
    const result = await authAPI.login({ email: 'a@example.com', password: 'x' })
    expect(result.isLocked).toBe(true)
    expect(result.lockoutSeconds).toBe(900)
  })

  it('同一 IP 請求過快的 429 不算帳號鎖定，只顯示錯誤訊息', async () => {
    rejectWith(429, '請求過於頻繁，請稍後再試', { 'retry-after': '120' })
    const result = await authAPI.login({ email: 'a@example.com', password: 'x' })
    expect(result.isLocked).toBe(false)
    expect(result.error).toBe('請求過於頻繁，請稍後再試')
  })

  it('密碼錯誤：帶剩餘次數', async () => {
    rejectWith(401, 'Email 或密碼錯誤', { 'x-ratelimit-remaining': '3' })
    const result = await authAPI.login({ email: 'a@example.com', password: 'x' })
    expect(result.isLocked).toBe(false)
    expect(result.remainingAttempts).toBe(3)
  })
})
