/**
 * 把 API 錯誤轉成可以直接顯示的文字
 *
 * 後端的 detail 有三種形狀：
 * - 字串：一般錯誤
 * - 物件：帶 message 的結構化錯誤（內容審核、每日上限、Email 未驗證）
 * - 陣列：FastAPI 的 422 欄位驗證錯誤
 * 直接把物件或陣列塞進畫面會顯示成 JSON 或 [object Object]
 */
export function apiErrorMessage(err, fallback) {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string' && detail) return detail
  if (Array.isArray(detail)) {
    const first = detail.find((item) => typeof item?.msg === 'string')
    return first ? first.msg.replace(/^Value error, /, '') : fallback
  }
  if (typeof detail?.message === 'string' && detail.message) return detail.message
  return fallback
}

/**
 * 同上，但錯誤也可能來自前端自己丟出的 Error（例如 WebSocket 未連線）
 *
 * axios 錯誤的 message 是「Request failed with status code 400」這類技術字串，
 * 不能給使用者看；前端自己丟出的 Error 才直接顯示 message。
 */
export function errorMessage(err, fallback) {
  if (err?.isAxiosError || err?.response) return apiErrorMessage(err, fallback)
  return err?.message || fallback
}
