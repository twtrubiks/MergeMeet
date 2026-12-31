/**
 * Chat Store 測試
 *
 * 重點：未讀數以後端為準，以及 WebSocket 重連後重新加入聊天室並補抓訊息。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useChatStore } from '@/stores/chat'
import { useWebSocketStore, WS_CONNECTED } from '@/stores/websocket'
import apiClient from '@/api/client'

vi.mock('@/api/client', () => ({
  default: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
  refreshAuthToken: vi.fn(),
  handleSessionExpired: vi.fn()
}))

vi.mock('@/api/auth', () => ({ authAPI: { logout: vi.fn() } }))

const conversation = (matchId, unread) => ({ match_id: matchId, unread_count: unread })
const message = (id, minute) => ({
  id,
  match_id: 'm1',
  sender_id: 'other',
  content: id,
  sent_at: `2026-01-01T00:${String(minute).padStart(2, '0')}:00Z`,
  is_read: '2026-01-01T01:00:00Z'
})

describe('Chat Store', () => {
  let store
  let wsStore
  let handlers

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    wsStore = useWebSocketStore()
    // 攔截處理器註冊，測試中直接呼叫（等同 websocket store 收到該類型訊息）
    handlers = {}
    wsStore.onMessage = vi.fn((type, handler) => {
      handlers[type] = handler
      return () => {}
    })
    wsStore.joinMatch = vi.fn(() => true)
    wsStore.sendReadReceipt = vi.fn(() => true)
    store = useChatStore()
    store.initChatHandlers()
  })

  describe('fetchConversations 的未讀數', () => {
    it('本地為 0 的對話，後端回報有未讀時以後端為準（斷線期間漏收的訊息）', async () => {
      store.conversations = [conversation('m1', 0), conversation('m2', 0)]
      apiClient.get.mockResolvedValue({ data: [conversation('m1', 3), conversation('m2', 0)] })

      await store.fetchConversations()

      expect(store.conversations.map((c) => c.unread_count)).toEqual([3, 0])
      expect(store.unreadCount).toBe(3)
    })

    it('目前開著的聊天室維持 0（已讀回條可能還沒寫進資料庫）', async () => {
      store.conversations = [conversation('m1', 0), conversation('m2', 0)]
      store.currentMatchId = 'm1'
      apiClient.get.mockResolvedValue({ data: [conversation('m1', 2), conversation('m2', 5)] })

      await store.fetchConversations()

      expect(store.conversations.map((c) => c.unread_count)).toEqual([0, 5])
    })
  })

  describe('WebSocket（重新）連線後的同步', () => {
    it('在聊天室內重連：重新 join_match，並併入漏掉的訊息而不洗掉已載入的舊訊息', async () => {
      store.currentMatchId = 'm1'
      store.messages = { m1: [message('old-1', 1), message('old-2', 2)] }
      apiClient.get.mockResolvedValue({
        data: { messages: [message('old-2', 2), message('missed', 3)], has_more: true }
      })

      await handlers[WS_CONNECTED]({ type: WS_CONNECTED })

      expect(wsStore.joinMatch).toHaveBeenCalledWith('m1')
      expect(apiClient.get).toHaveBeenCalledWith('/messages/matches/m1/messages', {
        params: { limit: 50 }
      })
      expect(store.messages.m1.map((m) => m.id)).toEqual(['old-1', 'old-2', 'missed'])
    })

    it('不在聊天室、也沒載入過對話列表時不發任何請求', async () => {
      await handlers[WS_CONNECTED]({ type: WS_CONNECTED })

      expect(wsStore.joinMatch).not.toHaveBeenCalled()
      expect(apiClient.get).not.toHaveBeenCalled()
    })

    it('已載入過對話列表時重新抓取，補上斷線期間的未讀數', async () => {
      store.conversations = [conversation('m1', 0)]
      apiClient.get.mockResolvedValue({ data: [conversation('m1', 4)] })

      await handlers[WS_CONNECTED]({ type: WS_CONNECTED })

      expect(apiClient.get).toHaveBeenCalledWith('/messages/conversations')
      expect(store.conversations[0].unread_count).toBe(4)
    })

    it('補抓失敗不拋出例外（連線本身已成功）', async () => {
      store.currentMatchId = 'm1'
      apiClient.get.mockRejectedValue(new Error('network'))

      await expect(handlers[WS_CONNECTED]({ type: WS_CONNECTED })).resolves.toBeUndefined()
    })
  })
})
