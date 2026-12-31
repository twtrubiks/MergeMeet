import { describe, it, expect } from 'vitest'
import { formatTrustReason } from '@/utils/trustLog'

const PEER_ID = '550e8400-e29b-41d4-a716-446655440000'

describe('formatTrustReason', () => {
  it('沒有原因時顯示 -', () => {
    expect(formatTrustReason({ reason: null })).toBe('-')
    expect(formatTrustReason({})).toBe('-')
  })

  it('喜歡、配對、封鎖顯示對方的 Email 而不是內部格式', () => {
    for (const action of ['received_like', 'match_created', 'blocked_by']) {
      expect(
        formatTrustReason({ reason: `${action}:${PEER_ID}`, related_user_email: 'a@example.com' })
      ).toBe('對象：a@example.com')
    }
  })

  it('對方帳號已刪除時不顯示 ID', () => {
    expect(formatTrustReason({ reason: `received_like:${PEER_ID}`, related_user_email: null })).toBe(
      '對象：帳號已不存在'
    )
  })

  it('配對內互動的英文原因轉成中文', () => {
    expect(formatTrustReason({ reason: `Received response in match ${PEER_ID}` })).toBe(
      '配對中收到對方回覆（配對 550e8400）'
    )
    expect(formatTrustReason({ reason: `Responded in match ${PEER_ID}` })).toBe(
      '配對中回覆對方（配對 550e8400）'
    )
  })

  it('其他原因原樣顯示', () => {
    expect(formatTrustReason({ reason: '每日自動恢復' })).toBe('每日自動恢復')
  })
})
