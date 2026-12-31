/**
 * 信任分數日誌的顯示工具（管理後台）
 */

// 以「動作:對方用戶 ID」記錄的原因（後端用來防止同一對象重複加扣分）
const PEER_REASON = /^(received_like|match_created|blocked_by):[0-9a-f-]{36}$/i

// 配對內互動的原因（後端以英文記錄）
const MATCH_REASONS = [
  [/^Received response in match ([0-9a-f-]+)$/i, '配對中收到對方回覆'],
  [/^Responded in match ([0-9a-f-]+)$/i, '配對中回覆對方']
]

/**
 * 把信任分日誌的原因轉成管理員看得懂的文字
 * @param {{ reason?: string|null, related_user_email?: string|null }} log
 * @returns {string}
 */
export function formatTrustReason(log) {
  const reason = log?.reason
  if (!reason) return '-'

  if (PEER_REASON.test(reason)) {
    return `對象：${log.related_user_email || '帳號已不存在'}`
  }

  for (const [pattern, label] of MATCH_REASONS) {
    const matched = reason.match(pattern)
    if (matched) return `${label}（配對 ${matched[1].slice(0, 8)}）`
  }

  return reason
}
