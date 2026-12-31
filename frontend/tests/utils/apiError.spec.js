import { describe, it, expect } from 'vitest'
import { apiErrorMessage, errorMessage } from '@/utils/apiError'

const errorWith = (detail) => ({ response: { data: { detail } } })

describe('apiErrorMessage', () => {
  it('字串 detail 直接顯示', () => {
    expect(apiErrorMessage(errorWith('照片數量已達上限'), '上傳失敗')).toBe('照片數量已達上限')
  })

  it('結構化錯誤只顯示 message，不把整個物件印出來', () => {
    const err = errorWith({
      message: '顯示名稱包含不當內容',
      violations: ['顯示名稱 - SCAM: 詐騙'],
      action: 'REJECT'
    })
    expect(apiErrorMessage(err, '建立個人檔案失敗')).toBe('顯示名稱包含不當內容')
  })

  it('422 驗證錯誤顯示第一個欄位的訊息', () => {
    const err = errorWith([
      { loc: ['body', 'bio'], msg: 'Value error, 個人簡介太長', type: 'value_error' }
    ])
    expect(apiErrorMessage(err, '更新失敗')).toBe('個人簡介太長')
  })

  it('沒有可顯示的內容時用預設訊息', () => {
    expect(apiErrorMessage(new Error('Network Error'), '連線失敗')).toBe('連線失敗')
    expect(apiErrorMessage(errorWith({ code: 'X' }), '操作失敗')).toBe('操作失敗')
    expect(apiErrorMessage(errorWith([]), '操作失敗')).toBe('操作失敗')
  })
})

describe('errorMessage', () => {
  it('axios 錯誤不顯示技術性的 message', () => {
    const err = Object.assign(new Error('Request failed with status code 400'), {
      isAxiosError: true,
      response: { data: { detail: '檔案不是有效的圖片' } }
    })
    expect(errorMessage(err, '發送圖片失敗')).toBe('檔案不是有效的圖片')

    const network = Object.assign(new Error('Network Error'), { isAxiosError: true })
    expect(errorMessage(network, '發送圖片失敗')).toBe('發送圖片失敗')
  })

  it('前端自己丟出的錯誤顯示 message', () => {
    expect(errorMessage(new Error('連線中斷，請稍後再試'), '發送失敗')).toBe('連線中斷，請稍後再試')
    expect(errorMessage(null, '發送失敗')).toBe('發送失敗')
  })
})
