/**
 * 認證相關 API
 */
import { apiErrorMessage } from '@/utils/apiError'
import apiClient from './client'

export const authAPI = {
  /**
   * 用戶註冊
   * @param {Object} data - 註冊資料
   * @param {string} data.email - Email
   * @param {string} data.password - 密碼
   * @param {string} data.date_of_birth - 出生日期 (YYYY-MM-DD)
   * @returns {Promise} 包含 access_token 和 refresh_token
   */
  async register(data) {
    const response = await apiClient.post('/auth/register', data)
    return response.data
  },

  /**
   * 用戶登入
   * @param {Object} credentials - 登入憑證
   * @param {string} credentials.email - Email
   * @param {string} credentials.password - 密碼
   * @returns {Promise} 包含 success 狀態、data 或錯誤資訊（含登入限制資訊）
   */
  async login(credentials) {
    try {
      const response = await apiClient.post('/auth/login', credentials)
      return { success: true, data: response.data }
    } catch (err) {
      // 解析登入限制相關的 headers
      const headers = err.response?.headers || {}
      const remainingAttempts = parseInt(headers['x-ratelimit-remaining'], 10)
      const lockoutSeconds = parseInt(headers['x-lockout-seconds'], 10)

      return {
        success: false,
        error: apiErrorMessage(err, '登入失敗'),
        remainingAttempts: isNaN(remainingAttempts) ? null : remainingAttempts,
        lockoutSeconds: isNaN(lockoutSeconds) ? 0 : lockoutSeconds,
        // 429 有兩種：帳號鎖定（帶 X-Lockout-Seconds）與同一 IP 請求過快。
        // 後者沒有鎖定秒數，當成鎖定會讓登入表單消失且倒數永遠停在 0:00
        isLocked: err.response?.status === 429 && lockoutSeconds > 0
      }
    }
  },

  /**
   * 驗證 Email
   * @param {Object} data - 驗證資料
   * @param {string} data.email - Email
   * @param {string} data.verification_code - 驗證碼
   * @returns {Promise}
   */
  async verifyEmail(data) {
    const response = await apiClient.post('/auth/verify-email', data)
    return response.data
  },

  /**
   * 重新發送驗證碼
   * @param {string} email - Email
   * @returns {Promise}
   */
  async resendVerification(email) {
    const response = await apiClient.post('/auth/resend-verification', null, {
      params: { email }
    })
    return response.data
  },

  /**
   * 修改密碼（已登入用戶）
   * @param {Object} data - 密碼資料
   * @param {string} data.current_password - 當前密碼
   * @param {string} data.new_password - 新密碼
   * @returns {Promise} 包含 message 和 tokens_invalidated
   */
  async changePassword(data) {
    const response = await apiClient.post('/auth/change-password', data)
    return response.data
  },

  /**
   * 用戶登出
   *
   * - 將 Access Token 和 Refresh Token 加入黑名單
   * - 清除所有認證 Cookie
   * @returns {Promise} 包含 message、user_id、tokens_invalidated
   */
  async logout() {
    const response = await apiClient.post('/auth/logout')
    return response.data
  },

  /**
   * 刪除帳號（軟刪除 + 30 天寬限期）
   * @param {Object} data - 驗證資料
   * @param {string} data.password - 當前密碼
   * @returns {Promise} 包含 message、deleted_at、restore_deadline
   */
  async deleteAccount(data) {
    const response = await apiClient.post('/auth/delete-account', data)
    return response.data
  }
}
