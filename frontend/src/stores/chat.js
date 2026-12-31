/**
 * Chat Store
 * 管理聊天相關狀態和 API 呼叫
 *
 * 重構說明：
 * - 移除內部 WebSocket 實例，改用全域 WebSocketStore
 * - WebSocket 連接由 App.vue 統一管理
 * - 本 Store 只負責聊天業務邏輯和訊息處理器註冊
 */
import { apiErrorMessage, errorMessage } from '@/utils/apiError'
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import apiClient from '@/api/client'
import { useWebSocketStore, WS_CONNECTED } from './websocket'
import { useUserStore } from './user'
import { useNotificationStore } from './notification'
import { logger } from '@/utils/logger'

export const useChatStore = defineStore('chat', () => {
  // 使用全域 WebSocket Store（不再自己創建實例）
  const wsStore = useWebSocketStore()

  // State
  const conversations = ref([]) // 對話列表
  const messages = ref({}) // matchId -> messages array
  const currentMatchId = ref(null)
  const loading = ref(false)
  const error = ref(null)
  const typingUsers = ref({}) // matchId -> userId (正在打字的用戶)

  // Getters
  const currentConversation = computed(() => {
    return conversations.value.find((c) => c.match_id === currentMatchId.value)
  })

  const currentMessages = computed(() => {
    if (!currentMatchId.value) return []
    return messages.value[currentMatchId.value] || []
  })

  const unreadCount = computed(() => {
    return conversations.value.reduce((sum, conv) => sum + conv.unread_count, 0)
  })

  const isTyping = computed(() => {
    if (!currentMatchId.value) return false
    return !!typingUsers.value[currentMatchId.value]
  })

  /**
   * 初始化聊天訊息處理器
   *
   * 重構說明：
   * - 不再負責 WebSocket 連接（由 App.vue 統一管理）
   * - 只負責註冊聊天相關的訊息處理器
   * - 返回取消註冊函數，供組件卸載時調用
   *
   * @returns {function} 取消註冊所有處理器的函數
   */
  const initChatHandlers = () => {
    // 註冊訊息處理器
    const unsubscribers = [
      wsStore.onMessage('new_message', handleNewMessage),
      wsStore.onMessage('typing', handleTypingIndicator),
      wsStore.onMessage('read_receipt', handleReadReceipt),
      wsStore.onMessage('message_deleted', handleMessageDeleted),
      wsStore.onMessage(WS_CONNECTED, handleConnected)
    ]

    logger.debug('[ChatStore] Chat handlers registered')

    // 返回取消註冊函數
    return () => {
      unsubscribers.forEach((unsub) => unsub())
      logger.debug('[ChatStore] Chat handlers unregistered')
    }
  }

  /**
   * 獲取對話列表
   *
   * 未讀數以後端為準，唯一例外是「目前開著的聊天室」：
   * 用戶正在看，但已讀回條可能還沒寫進資料庫，後端回的未讀數會是舊值。
   *
   * 不可擴大成「本地為 0 就保留 0」：斷線期間沒收到的新訊息，本地也是 0，
   * 這樣會把後端回報的未讀數全部蓋掉，要重新整理頁面才看得到。
   */
  const fetchConversations = async () => {
    loading.value = true
    error.value = null
    try {
      const response = await apiClient.get('/messages/conversations')
      const newConversations = response.data

      newConversations.forEach((conv) => {
        if (conv.match_id === currentMatchId.value && conv.unread_count > 0) {
          logger.debug('[Chat] Preserving local read state for open room:', conv.match_id)
          conv.unread_count = 0
        }
      })

      conversations.value = newConversations
      return newConversations
    } catch (err) {
      error.value = apiErrorMessage(err, '無法取得對話列表')
      throw err
    } finally {
      loading.value = false
    }
  }

  /**
   * 獲取聊天記錄 (Cursor-based pagination)
   *
   * @param {string} matchId - 配對 ID
   * @param {string|null} beforeId - Cursor: 載入比此訊息 ID 更早的訊息
   * @param {number} limit - 每次載入數量
   * @returns {Promise<Object>} API 回應 (含 messages, has_more, next_cursor, total)
   *
   * 使用方式：
   * - 初次載入：fetchChatHistory(matchId) - 取最新 50 條
   * - 載入更多：fetchChatHistory(matchId, next_cursor) - 取更早的訊息
   */
  const fetchChatHistory = async (matchId, beforeId = null, limit = 50, { merge = false } = {}) => {
    loading.value = true
    error.value = null
    try {
      const params = { limit }
      if (beforeId) {
        params.before_id = beforeId
      }

      const response = await apiClient.get(`/messages/matches/${matchId}/messages`, {
        params
      })

      if (beforeId) {
        // 載入更多歷史訊息：將歷史訊息插入到開頭
        // response.data.messages 是正序（舊的在前）
        const existingMessages = messages.value[matchId] || []
        messages.value[matchId] = [...response.data.messages, ...existingMessages]
      } else if (merge && messages.value[matchId]?.length) {
        // 重連後補抓：只補上本地沒有的訊息，保留已往上載入的舊訊息與分頁位置
        const knownIds = new Set(messages.value[matchId].map((m) => m.id))
        const missed = response.data.messages.filter((m) => !knownIds.has(m.id))
        if (missed.length > 0) {
          messages.value[matchId] = [...messages.value[matchId], ...missed].sort(
            (a, b) => new Date(a.sent_at) - new Date(b.sent_at)
          )
        }
      } else {
        // 初次載入：直接覆蓋（API 是權威來源）
        messages.value[matchId] = response.data.messages
      }

      logger.debug('[Chat] Fetched messages:', {
        matchId,
        beforeId,
        count: response.data.messages.length,
        hasMore: response.data.has_more,
        nextCursor: response.data.next_cursor
      })

      return response.data
    } catch (err) {
      error.value = apiErrorMessage(err, '無法取得聊天記錄')
      throw err
    } finally {
      loading.value = false
    }
  }

  /**
   * 發送訊息
   */
  const sendMessage = async (matchId, content, messageType = 'TEXT') => {
    if (!content.trim()) {
      return
    }

    try {
      // 透過全域 WebSocket Store 發送
      const success = wsStore.sendChatMessage(matchId, content, messageType)

      if (!success) {
        throw new Error('WebSocket 未連接')
      }

      // 訊息會透過 WebSocket 的 new_message 事件返回並加入到列表中
    } catch (err) {
      error.value = errorMessage(err, '發送訊息失敗')
      throw err
    }
  }

  /**
   * 標記訊息為已讀（使用 WebSocket 即時處理）
   *
   * 重構說明：
   * - 改為只用 WebSocket 處理已讀回條（業界標準做法）
   * - WebSocket 即時性更好，適合聊天場景
   * - 避免 REST API 和 WebSocket 的重複處理和競爭條件
   * - 參考：WhatsApp、Telegram 都只用 WebSocket 處理即時已讀狀態
   */
  const markAsRead = async (messageIds) => {
    if (!messageIds || messageIds.length === 0) {
      return
    }

    // 只通過全域 WebSocket Store 發送已讀回條
    // 後端會標記資料庫並通知對方
    messageIds.forEach((msgId) => {
      wsStore.sendReadReceipt(msgId)
    })

    logger.debug('[Chat] Sent read receipts via WebSocket:', messageIds)
  }

  /**
   * 標記對話中所有未讀訊息為已讀
   *
   * 優化：無論有沒有未讀訊息，都將本地 unread_count 設為 0
   * 因為用戶進入聊天室就表示已經看到所有訊息
   */
  const markConversationAsRead = async (matchId) => {
    // 先更新本地對話列表的未讀數（無論如何都設為 0）
    // 這確保用戶離開聊天室後看到的是已讀狀態
    const conv = conversations.value.find((c) => c.match_id === matchId)
    if (conv && conv.unread_count > 0) {
      conv.unread_count = 0
      logger.debug('[Chat] Set conversation unread_count to 0:', matchId)
    }

    // 如果有訊息，發送已讀回條
    if (!messages.value[matchId]) return

    const unreadMessages = messages.value[matchId]
      .filter((m) => !m.is_read && m.sender_id !== currentUserId())
      .map((m) => m.id)

    if (unreadMessages.length > 0) {
      await markAsRead(unreadMessages)
    }
  }

  /**
   * 刪除訊息
   */
  const deleteMessage = async (messageId) => {
    try {
      await apiClient.delete(`/messages/${messageId}`)

      // 從本地狀態移除（使用 filter 創建新陣列觸發 Vue 響應式）
      for (const matchId in messages.value) {
        const index = messages.value[matchId].findIndex((m) => m.id === messageId)
        if (index > -1) {
          messages.value[matchId] = messages.value[matchId].filter((m) => m.id !== messageId)
          break
        }
      }
    } catch (err) {
      error.value = apiErrorMessage(err, '刪除訊息失敗')
      throw err
    }
  }

  /**
   * 上傳聊天圖片
   * @param {string} matchId - 配對 ID
   * @param {File} file - 圖片檔案
   * @returns {Promise<Object>} 上傳結果 (含 image_url, thumbnail_url, width, height, is_gif)
   */
  const uploadChatImage = async (matchId, file) => {
    try {
      const formData = new FormData()
      formData.append('file', file)

      const response = await apiClient.post(`/messages/matches/${matchId}/upload-image`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      })

      logger.debug('[Chat] Image uploaded:', response.data)
      return response.data
    } catch (err) {
      error.value = apiErrorMessage(err, '上傳圖片失敗')
      throw err
    }
  }

  /**
   * 發送圖片訊息
   * @param {string} matchId - 配對 ID
   * @param {Object} imageData - 圖片資料 (來自 uploadChatImage)
   */
  const sendImageMessage = async (matchId, imageData) => {
    const content = JSON.stringify({
      image_url: imageData.image_url,
      thumbnail_url: imageData.thumbnail_url,
      width: imageData.width,
      height: imageData.height
    })

    const messageType = imageData.is_gif ? 'GIF' : 'IMAGE'

    try {
      await sendMessage(matchId, content, messageType)
      logger.debug('[Chat] Image message sent:', { matchId, messageType })
    } catch (err) {
      error.value = errorMessage(err, '發送圖片訊息失敗')
      throw err
    }
  }

  /**
   * 發送打字指示器
   */
  const sendTyping = (matchId, isTyping) => {
    wsStore.sendTypingIndicator(matchId, isTyping)
  }

  /**
   * 加入配對聊天室
   * @returns {Promise<Object>} API 回應 (含 has_more, next_cursor 供前端分頁使用)
   */
  const joinMatchRoom = async (matchId) => {
    currentMatchId.value = matchId
    wsStore.joinMatch(matchId)

    // 每次進入聊天室都重新載入最新訊息
    // 這確保用戶能看到離開期間的新訊息
    const result = await fetchChatHistory(matchId)

    // 調用後端 API 標記所有未讀訊息為已讀（包括因分頁未載入的舊訊息）
    // 這是關鍵修正：確保資料庫中的 is_read 被正確更新
    try {
      await apiClient.post(`/messages/matches/${matchId}/read-all`)
      logger.debug('[Chat] Marked all messages as read via API:', matchId)
    } catch (err) {
      logger.error('[Chat] Failed to mark all messages as read:', err)
    }

    // 更新本地對話列表的未讀數
    const conv = conversations.value.find((c) => c.match_id === matchId)
    if (conv && conv.unread_count > 0) {
      conv.unread_count = 0
    }

    // 發送 WebSocket 已讀回條（通知對方）
    await markConversationAsRead(matchId)

    // 同步清除對應的訊息通知（讓通知鈴鐺數字也減少，並持久化到資料庫）
    const notificationStore = useNotificationStore()
    await notificationStore.markMessageNotificationsAsReadByMatchIdAPI(matchId)

    // 返回結果供前端使用 cursor 資訊
    return result
  }

  /**
   * 離開配對聊天室
   */
  const leaveMatchRoom = () => {
    if (currentMatchId.value) {
      wsStore.leaveMatch(currentMatchId.value)
      currentMatchId.value = null
    }
  }

  /**
   * WebSocket 連線（含重連）完成後的同步
   *
   * 伺服器端的聊天室成員資格隨連線消失，重連後必須重新加入，否則：
   * 自己送出的訊息不會回顯、對方的新訊息只變成鈴鐺通知、打字狀態被拒絕。
   * 斷線期間漏掉的訊息與未讀數也在這裡補抓。
   */
  const handleConnected = async () => {
    const matchId = currentMatchId.value
    try {
      if (matchId) {
        wsStore.joinMatch(matchId)
        await fetchChatHistory(matchId, null, 50, { merge: true })
        await markConversationAsRead(matchId)
      }
      if (conversations.value.length > 0) {
        await fetchConversations()
      }
    } catch (err) {
      logger.error('[Chat] Resync after (re)connect failed:', err)
    }
  }

  /**
   * 處理新訊息事件
   */
  const handleNewMessage = async (data) => {
    const message = data.message
    const matchId = message.match_id

    logger.debug('[Chat] Received new message:', {
      matchId,
      messageId: message.id,
      messageType: message.message_type
    })

    // 確保該配對的訊息陣列存在，使用解構賦值確保響應式
    if (!messages.value[matchId]) {
      messages.value = {
        ...messages.value,
        [matchId]: []
      }
    }

    // 檢查是否已存在 (避免重複)
    const exists = messages.value[matchId].some((m) => m.id === message.id)
    if (!exists) {
      // 使用解構賦值更新陣列，確保響應式更新
      messages.value[matchId] = [...messages.value[matchId], message]
      logger.debug('[Chat] Message added to store:', {
        matchId,
        totalMessages: messages.value[matchId].length
      })
    } else {
      logger.debug('[Chat] Message already exists, skipping')
    }

    // 更新對話列表中的最後一條訊息
    const conv = conversations.value.find((c) => c.match_id === matchId)
    if (conv) {
      conv.last_message = message

      // 處理未讀計數和已讀標記
      if (message.sender_id !== currentUserId()) {
        // 如果在當前聊天室，立即標記為已讀
        if (matchId === currentMatchId.value) {
          // 立即標記這條訊息為已讀
          await markAsRead([message.id])
        } else {
          // 不在當前聊天室，增加未讀計數
          conv.unread_count = (conv.unread_count || 0) + 1
        }
      }

      // 將對話移到列表頂部
      conversations.value = [conv, ...conversations.value.filter((c) => c.match_id !== matchId)]
    }
  }

  /**
   * 處理打字指示器
   */
  const handleTypingIndicator = (data) => {
    logger.debug('[Chat] Received typing indicator:', data)
    const { match_id, user_id, is_typing } = data

    if (is_typing) {
      // 使用 spread operator 創建新物件以觸發 Vue 響應式更新
      typingUsers.value = { ...typingUsers.value, [match_id]: user_id }
      logger.debug('[Chat] User typing:', { match_id, user_id })
      // 3 秒後自動清除
      setTimeout(() => {
        if (typingUsers.value[match_id] === user_id) {
          // 使用解構移除屬性並創建新物件
          const { [match_id]: _, ...rest } = typingUsers.value
          typingUsers.value = rest
          logger.debug('[Chat] Typing timeout cleared')
        }
      }, 3000)
    } else {
      // 使用解構移除屬性並創建新物件
      const { [match_id]: _, ...rest } = typingUsers.value
      typingUsers.value = rest
      logger.debug('[Chat] Typing stopped')
    }
  }

  /**
   * 處理已讀回條
   */
  const handleReadReceipt = (data) => {
    logger.debug('[Chat] Received read receipt:', data)
    const { message_id, read_at } = data

    // 更新訊息狀態（使用 map 創建新陣列觸發 Vue 響應式）
    for (const matchId in messages.value) {
      const messageIndex = messages.value[matchId].findIndex((m) => m.id === message_id)
      if (messageIndex > -1) {
        // 創建新陣列以觸發 Vue 響應式更新
        messages.value[matchId] = messages.value[matchId].map((m, index) =>
          index === messageIndex ? { ...m, is_read: read_at } : m
        )
        logger.debug('[Chat] Message marked as read:', message_id)
        break
      }
    }
  }

  /**
   * 處理訊息刪除事件（來自 WebSocket）
   */
  const handleMessageDeleted = (data) => {
    const { message_id, match_id } = data

    logger.debug('[Chat] Received message_deleted event:', data)

    // 從本地狀態移除訊息（使用 filter 創建新陣列觸發 Vue 響應式）
    if (messages.value[match_id]) {
      const before = messages.value[match_id].length
      messages.value[match_id] = messages.value[match_id].filter((m) => m.id !== message_id)
      if (messages.value[match_id].length < before) {
        logger.debug('[Chat] Message removed from local state:', message_id)
      }
    }
  }

  /**
   * 獲取當前用戶 ID (從 user store)
   */
  const currentUserId = () => {
    const userStore = useUserStore()
    return userStore.user?.id
  }

  /**
   * 清除錯誤訊息
   */
  const clearError = () => {
    error.value = null
  }

  /**
   * 重置 Store
   */
  const $reset = () => {
    conversations.value = []
    messages.value = {}
    currentMatchId.value = null
    loading.value = false
    error.value = null
    typingUsers.value = {}
    // 不再由 Chat Store 管理 WebSocket 連接
  }

  return {
    // State
    conversations,
    messages,
    currentMatchId,
    loading,
    error,
    typingUsers,

    // Getters
    currentConversation,
    currentMessages,
    unreadCount,
    isTyping,

    // WebSocket（全域 Store 參考）
    wsStore,
    initChatHandlers,

    // Actions
    fetchConversations,
    fetchChatHistory,
    sendMessage,
    markAsRead,
    markConversationAsRead,
    deleteMessage,
    uploadChatImage,
    sendImageMessage,
    sendTyping,
    joinMatchRoom,
    leaveMatchRoom,
    clearError,
    $reset
  }
})
