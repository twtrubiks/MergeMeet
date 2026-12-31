<template>
  <div class="chat-page">
    <n-spin :show="chatStore.loading">
      <!-- 聊天室頭部 -->
      <div class="chat-header">
        <n-button text class="back-button" @click="goBack">
          <template #icon>
            <Icon name="back" size="md" label="返回" />
          </template>
        </n-button>

        <div
          v-if="currentConversation"
          class="chat-user-info clickable"
          role="button"
          tabindex="0"
          :aria-label="`查看 ${currentConversation.other_user_name} 的詳情`"
          @click="openUserDetail"
          @keydown.enter="openUserDetail"
        >
          <n-avatar
            :src="
              currentConversation.other_user_avatar_thumb || currentConversation.other_user_avatar
            "
            :fallback-src="defaultAvatar"
            size="medium"
            round
            object-fit="cover"
          />
          <div class="user-details">
            <div class="user-name">{{ currentConversation.other_user_name }}</div>
            <div class="user-hint">點擊查看詳情</div>
          </div>
        </div>

        <!-- 更多選項按鈕 -->
        <n-dropdown
          v-if="currentConversation"
          :options="moreOptions"
          trigger="click"
          @select="handleMoreAction"
        >
          <n-button text class="more-button">
            <template #icon>
              <Icon name="ellipsis-vertical" size="md" label="更多選項" />
            </template>
          </n-button>
        </n-dropdown>
      </div>

      <!-- 訊息列表 -->
      <div ref="messageListRef" class="message-list" @scroll="handleScroll">
        <div v-if="!chatStore.currentMessages.length" class="empty-state">
          <n-empty description="還沒有訊息，開始聊天吧！" />
        </div>

        <div v-else class="messages-container">
          <!-- 載入更多指示器 -->
          <div v-if="isLoadingMore" class="loading-more">
            <n-spin size="small" />
            <span>載入中...</span>
          </div>
          <div v-else-if="!hasMore && chatStore.currentMessages.length > 0" class="no-more">
            <span>沒有更多訊息了</span>
          </div>

          <MessageBubble
            v-for="message in chatStore.currentMessages"
            :key="message.id"
            :message="message"
            :is-own="message.sender_id === userStore.user?.id"
            :show-avatar="message.sender_id !== userStore.user?.id"
            :other-user-avatar="
              currentConversation?.other_user_avatar_thumb || currentConversation?.other_user_avatar
            "
            @delete="handleDeleteMessage"
            @preview-image="handlePreviewImage"
          />
        </div>
      </div>

      <!-- 打字指示器（固定在輸入框上方） -->
      <div v-if="chatStore.isTyping" class="typing-indicator-fixed">
        <div class="typing-dots">
          <span></span>
          <span></span>
          <span></span>
        </div>
        <span class="typing-text">{{ currentConversation?.other_user_name }} 正在輸入...</span>
      </div>

      <!-- 輸入區域 -->
      <div class="chat-input-area">
        <!-- 圖片選擇器 -->
        <ChatImagePicker
          :match-id="matchId"
          :disabled="!wsStore.isConnected"
          @image-sent="handleImageSent"
        />

        <n-input
          v-model:value="messageInput"
          type="textarea"
          placeholder="輸入訊息..."
          :autosize="{
            minRows: 1,
            maxRows: 4
          }"
          :disabled="!wsStore.isConnected"
          @keydown.enter.exact="handleSendMessage"
          @input="handleTyping"
        />
        <n-button
          type="primary"
          :disabled="!messageInput.trim() || !wsStore.isConnected"
          class="send-button"
          @click="handleSendMessage"
        >
          <template #icon>
            <Icon name="send" size="sm" decorative />
          </template>
          發送
        </n-button>
      </div>

      <!-- WebSocket 連接狀態提示（只在初始化完成後顯示，避免初始連接時閃現） -->
      <div v-if="!isInitializing && !wsStore.isConnected" class="connection-warning">
        <n-alert type="warning" :show-icon="false"> 連接已斷開，正在重新連接... </n-alert>
      </div>
    </n-spin>

    <!-- 舉報對話框 -->
    <ReportModal
      :show="showReportModal"
      :reported-user="reportedUserData"
      @close="showReportModal = false"
      @reported="handleReported"
    />

    <!-- 圖片預覽燈箱 -->
    <ImagePreviewModal v-model:show="showImagePreview" :image-url="previewImageUrl" />

    <!-- 用戶詳情彈窗 -->
    <UserDetailModal :show="showUserDetail" :user="matchedUser || {}" @close="closeUserDetail" />
  </div>
</template>

<script setup>
import { apiErrorMessage, errorMessage } from '@/utils/apiError'
import { ref, computed, onMounted, onUnmounted, nextTick, watch, h } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NButton,
  NIcon,
  NAvatar,
  NInput,
  NEmpty,
  NSpin,
  NAlert,
  NDropdown,
  useMessage,
  useDialog
} from 'naive-ui'
// 保留 NIcon 和圖標導入用於 h() 渲染 dropdown 選項（n-dropdown API 要求）
import { BanOutline, AlertCircleOutline } from '@vicons/ionicons5'
import { useChatStore } from '@/stores/chat'
import Icon from '@/components/ui/Icon.vue'
import { useUserStore } from '@/stores/user'
import { useSafetyStore } from '@/stores/safety'
import { useWebSocketStore } from '@/stores/websocket'
import { useDiscoveryStore } from '@/stores/discovery'
import MessageBubble from '@/components/chat/MessageBubble.vue'
import ChatImagePicker from '@/components/chat/ChatImagePicker.vue'
import ImagePreviewModal from '@/components/chat/ImagePreviewModal.vue'
import ReportModal from '@/components/ReportModal.vue'
import UserDetailModal from '@/components/UserDetailModal.vue'
import { logger } from '@/utils/logger'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const dialog = useDialog()
const chatStore = useChatStore()
const userStore = useUserStore()
const safetyStore = useSafetyStore()
const wsStore = useWebSocketStore()
const discoveryStore = useDiscoveryStore()

const matchId = computed(() => route.params.matchId)

// 用戶詳情 Modal 狀態
const showUserDetail = ref(false)
const matchedUser = ref(null)
const messageInput = ref('')
const messageListRef = ref(null)
const typingTimer = ref(null)
const defaultAvatar = '/default-avatar.svg'

// Cursor-based 分頁載入狀態
const nextCursor = ref(null) // 下一頁的 cursor（最舊訊息 ID）
const hasMore = ref(true)
const isLoadingMore = ref(false)

// WebSocket 初始化狀態（避免初始化期間顯示斷線警告）
const isInitializing = ref(true)

// WebSocket 錯誤處理器取消訂閱函數
let unsubscribeError = null

// 圖片預覽燈箱
const showImagePreview = ref(false)
const previewImageUrl = ref('')

// 舉報功能
const showReportModal = ref(false)
const reportedUserData = computed(() => {
  if (!currentConversation.value) return null
  return {
    user_id: currentConversation.value.other_user_id,
    display_name: currentConversation.value.other_user_name
  }
})

const currentConversation = computed(() => chatStore.currentConversation)
const otherUserId = computed(() => currentConversation.value?.other_user_id)

// 更多選項下拉選單
const moreOptions = computed(() => [
  {
    label: '封鎖用戶',
    key: 'block',
    icon: () => h(NIcon, null, { default: () => h(BanOutline) })
  },
  {
    label: '舉報用戶',
    key: 'report',
    icon: () => h(NIcon, null, { default: () => h(AlertCircleOutline) })
  }
])

// 返回上一頁
const goBack = () => {
  router.push('/messages')
}

/**
 * 開啟用戶詳情 Modal
 * 從 discoveryStore 獲取完整的 ProfileCard 資料
 */
const openUserDetail = async () => {
  if (!currentConversation.value) return

  try {
    // 確保已載入配對列表
    if (!discoveryStore.matches.length) {
      await discoveryStore.fetchMatches()
    }

    // 從配對列表中找到對應的用戶資料
    const match = discoveryStore.matches.find((m) => m.match_id === matchId.value)

    if (match) {
      matchedUser.value = match.matched_user
      showUserDetail.value = true
    } else {
      // 如果在配對列表中找不到，使用基本資訊
      matchedUser.value = {
        display_name: currentConversation.value.other_user_name,
        photos: currentConversation.value.other_user_avatar
          ? [currentConversation.value.other_user_avatar]
          : []
      }
      showUserDetail.value = true
    }
  } catch (error) {
    logger.error('無法載入用戶詳情:', error)
    message.error('無法載入用戶詳情')
  }
}

/**
 * 關閉用戶詳情 Modal
 */
const closeUserDetail = () => {
  showUserDetail.value = false
  matchedUser.value = null
}

// 刪除訊息
const handleDeleteMessage = (messageId) => {
  dialog.warning({
    title: '刪除訊息',
    content: '確定要刪除這則訊息嗎？此操作無法復原。',
    positiveText: '刪除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await chatStore.deleteMessage(messageId)
        message.success('訊息已刪除')
      } catch (error) {
        message.error(errorMessage(error, '刪除失敗'))
      }
    }
  })
}

// 處理更多選項動作
const handleMoreAction = (key) => {
  if (!otherUserId.value) {
    message.error('無法獲取用戶資訊')
    return
  }

  if (key === 'block') {
    handleBlockUser()
  } else if (key === 'report') {
    handleReportUser()
  }
}

// 封鎖用戶
const handleBlockUser = () => {
  dialog.warning({
    title: '封鎖用戶',
    content: `確定要封鎖 ${currentConversation.value?.other_user_name} 嗎？封鎖後將無法看到對方的個人資料、無法配對，且對方無法向你發送訊息。`,
    positiveText: '確定封鎖',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await safetyStore.blockUser(otherUserId.value, '從聊天頁面封鎖')
        message.success('已成功封鎖該用戶')
        // 封鎖成功後返回訊息列表
        router.push('/messages')
      } catch (error) {
        message.error(errorMessage(error, '封鎖失敗'))
      }
    }
  })
}

// 舉報用戶
const handleReportUser = () => {
  if (!otherUserId.value) {
    message.error('無法獲取用戶資訊')
    return
  }
  showReportModal.value = true
}

// 舉報成功處理
const handleReported = () => {
  message.success('舉報已送出，感謝您的協助')
  showReportModal.value = false
}

// 處理圖片預覽
const handlePreviewImage = (imageUrl) => {
  previewImageUrl.value = imageUrl
  showImagePreview.value = true
}

/**
 * 處理 WebSocket 錯誤訊息（包含內容審核失敗提示）
 */
const handleWebSocketError = (data) => {
  const serverMessage = data.message || '操作失敗'

  // 檢查是否為內容審核相關錯誤
  if (
    serverMessage.includes('不當內容') ||
    serverMessage.includes('已被系統拒絕') ||
    serverMessage.includes('內容違規') ||
    serverMessage.includes('審核')
  ) {
    message.warning(serverMessage, { duration: 5000 })
    logger.warn('[Chat.vue] Content moderation error:', serverMessage)
  } else {
    message.error(serverMessage)
    logger.error('[Chat.vue] WebSocket error:', serverMessage)
  }
}

// 處理圖片發送完成
const handleImageSent = () => {
  // 滾動到底部
  nextTick(() => {
    scrollToBottom()
  })
}

// 發送訊息
const handleSendMessage = async (event) => {
  // 如果是 Shift + Enter，允許換行
  if (event?.shiftKey) {
    return
  }

  // 輸入法（注音、倉頡等）選字中的 Enter 是確認選字，不是送出訊息
  if (event?.isComposing || event?.keyCode === 229) {
    return
  }

  event?.preventDefault()

  if (!messageInput.value.trim()) {
    return
  }

  try {
    await chatStore.sendMessage(matchId.value, messageInput.value.trim())
    messageInput.value = ''

    // 停止打字指示器
    chatStore.sendTyping(matchId.value, false)

    // 滾動到底部
    await nextTick()
    scrollToBottom()
  } catch (error) {
    message.error(errorMessage(error, '發送失敗'))
  }
}

// 處理打字事件
const handleTyping = () => {
  logger.debug('[Chat.vue] User typing, matchId:', matchId.value)

  // 發送正在打字的狀態
  chatStore.sendTyping(matchId.value, true)

  // 清除之前的計時器
  if (typingTimer.value) {
    clearTimeout(typingTimer.value)
  }

  // 3 秒後自動停止打字狀態
  typingTimer.value = setTimeout(() => {
    logger.debug('[Chat.vue] Typing timeout, sending stop')
    chatStore.sendTyping(matchId.value, false)
  }, 3000)
}

// 滾動到底部
const scrollToBottom = (smooth = true) => {
  if (messageListRef.value) {
    messageListRef.value.scrollTo({
      top: messageListRef.value.scrollHeight,
      behavior: smooth ? 'smooth' : 'auto'
    })
  }
}

// 載入更多歷史訊息 (Cursor-based pagination)
const loadMoreMessages = async () => {
  if (isLoadingMore.value || !hasMore.value || !nextCursor.value) {
    return
  }

  isLoadingMore.value = true

  try {
    // 保存當前滾動高度
    const scrollHeightBefore = messageListRef.value?.scrollHeight || 0
    const scrollTopBefore = messageListRef.value?.scrollTop || 0

    // 使用 cursor 載入更早的訊息
    const result = await chatStore.fetchChatHistory(matchId.value, nextCursor.value)

    // 更新分頁狀態
    hasMore.value = result.has_more
    nextCursor.value = result.next_cursor

    // 等待 DOM 更新後恢復滾動位置
    await nextTick()

    // 恢復滾動位置（加上新載入內容的高度）
    if (messageListRef.value) {
      const scrollHeightAfter = messageListRef.value.scrollHeight
      const heightDiff = scrollHeightAfter - scrollHeightBefore
      messageListRef.value.scrollTop = scrollTopBefore + heightDiff
    }
  } catch (error) {
    logger.error('載入更多訊息失敗:', error)
    message.error('載入更多訊息失敗')
  } finally {
    isLoadingMore.value = false
  }
}

// 處理滾動事件（實現滾動載入更多）
const handleScroll = () => {
  if (messageListRef.value) {
    const { scrollTop } = messageListRef.value

    // 如果滾動到頂部，載入更多歷史訊息
    if (scrollTop < 100 && !isLoadingMore.value && hasMore.value) {
      loadMoreMessages()
    }
  }
}

// 監聽訊息變化，自動滾動到底部
watch(
  () => chatStore.currentMessages.length,
  async (newLength, oldLength) => {
    if (newLength > oldLength) {
      await nextTick()
      scrollToBottom()
    }
  }
)

/**
 * 進入指定配對的聊天室：重置分頁、載入訊息、加入 WebSocket 聊天室
 *
 * 掛載時與路由的 matchId 改變時都會呼叫。/messages/A → /messages/B 只換參數，
 * Vue Router 會重用同一個元件實例而不重新掛載，所以不能只放在 onMounted。
 */
const enterRoom = async (targetMatchId) => {
  isInitializing.value = true
  nextCursor.value = null
  hasMore.value = true
  isLoadingMore.value = false
  messageInput.value = ''
  showUserDetail.value = false
  matchedUser.value = null

  try {
    // 載入對話列表（如果還沒載入）
    if (chatStore.conversations.length === 0) {
      await chatStore.fetchConversations()
    }

    // 加入聊天室並取得 cursor 資訊
    const result = await chatStore.joinMatchRoom(targetMatchId)

    // 等待期間用戶又切到別的聊天室：這次的結果已過時
    if (targetMatchId !== matchId.value) return

    // 從 API 回應中取得分頁資訊
    if (result) {
      hasMore.value = result.has_more ?? true
      nextCursor.value = result.next_cursor ?? null
    }

    // 滾動到底部
    await nextTick()
    scrollToBottom(false)
  } catch (error) {
    logger.error('[Chat.vue] Failed to enter chat room:', error)
    if (targetMatchId === matchId.value) {
      hasMore.value = false
      message.error(apiErrorMessage(error, '無法載入聊天記錄'))
    }
  } finally {
    if (targetMatchId === matchId.value) {
      // 初始化完成，現在可以顯示斷線警告了
      isInitializing.value = false
    }
  }
}

// 在聊天室 A 點了 B 的通知：先離開 A（清掉打字狀態），再進入 B
watch(matchId, (newMatchId, oldMatchId) => {
  if (!newMatchId || newMatchId === oldMatchId) return
  if (typingTimer.value) {
    clearTimeout(typingTimer.value)
    typingTimer.value = null
  }
  if (oldMatchId) {
    chatStore.sendTyping(oldMatchId, false)
  }
  chatStore.leaveMatchRoom()
  enterRoom(newMatchId)
})

onMounted(async () => {
  // 註冊 WebSocket 錯誤處理器（用於內容審核失敗提示）
  unsubscribeError = wsStore.onMessage('error', handleWebSocketError)

  // 初始化 WebSocket 並等待連接成功
  // 全域 WebSocket 已在 App.vue 中自動連接，這裡只需確認連接狀態
  if (!wsStore.isConnected) {
    try {
      await wsStore.connect()
      logger.debug('[Chat.vue] WebSocket connected successfully')
    } catch (error) {
      logger.error('[Chat.vue] Failed to connect WebSocket:', error)
      message.error('WebSocket 連接失敗')
    }
  }

  await enterRoom(matchId.value)
})

onUnmounted(() => {
  // 離開聊天室
  chatStore.leaveMatchRoom()

  // 清除打字計時器
  if (typingTimer.value) {
    clearTimeout(typingTimer.value)
  }

  // 取消 WebSocket 錯誤處理器訂閱
  if (unsubscribeError) {
    unsubscribeError()
    unsubscribeError = null
  }
})
</script>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background-color: var(--color-background-light);
}

/* 修復 n-spin 組件破壞 flex 佈局的問題 */
.chat-page :deep(.n-spin-container),
.chat-page :deep(.n-spin-content) {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0; /* 關鍵：允許 flex 子元素縮小 */
  overflow: hidden;
}

.chat-header {
  display: flex;
  align-items: center;
  padding: var(--space-3) var(--space-4);
  background-color: var(--color-surface);
  border-bottom: 1px solid var(--color-border-light);
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
  gap: var(--space-3);
}

.back-button {
  font-size: var(--font-size-2xl);
}

.chat-user-info {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  flex: 1;
}

.chat-user-info.clickable {
  cursor: pointer;
  padding: 8px;
  margin: -8px;
  border-radius: var(--radius-sm);
  transition: background-color 0.2s;
}

.chat-user-info.clickable:hover {
  background-color: rgba(0, 0, 0, 0.04);
}

.user-hint {
  font-size: var(--font-size-xs);
  color: var(--color-text-muted);
  margin-top: 2px;
}

.more-button {
  font-size: var(--font-size-2xl);
  flex-shrink: 0;
}

.user-details {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.user-name {
  font-size: var(--font-size-base);
  font-weight: 600;
  color: var(--color-text-primary);
}

/* 打字指示器（固定在輸入框上方） */
.typing-indicator-fixed {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-4);
  background: var(--color-primary-alpha-10);
  border-left: 3px solid var(--color-primary-500);
  font-size: var(--font-size-sm);
  color: var(--color-primary-500);
  animation: slideDown 0.3s ease;
}

.typing-dots {
  display: flex;
  gap: var(--space-1);
}

.typing-dots span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: var(--color-primary-500);
  animation: typing 1.4s infinite;
}

.typing-dots span:nth-child(2) {
  animation-delay: 0.2s;
}

.typing-dots span:nth-child(3) {
  animation-delay: 0.4s;
}

.typing-text {
  font-weight: 500;
}

@keyframes typing {
  0%,
  60%,
  100% {
    transform: translateY(0);
    opacity: 0.7;
  }
  30% {
    transform: translateY(-6px);
    opacity: 1;
  }
}

@keyframes slideDown {
  from {
    opacity: 0;
    transform: translateY(-10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.message-list {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-4);
  background-color: var(--color-background-light);
}

.empty-state {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
}

.messages-container {
  display: flex;
  flex-direction: column;
}

.loading-more {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: var(--space-3);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.no-more {
  display: flex;
  justify-content: center;
  padding: var(--space-3);
  color: var(--color-text-muted);
  font-size: var(--font-size-xs);
}

.chat-input-area {
  display: flex;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  background-color: var(--color-surface);
  border-top: 1px solid var(--color-border-light);
  align-items: flex-end;
}

.chat-input-area :deep(.n-input) {
  flex: 1;
}

.send-button {
  flex-shrink: 0;
}

.connection-warning {
  position: fixed;
  bottom: 80px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 1000;
  width: 90%;
  max-width: 400px;
}

/* 滾動條樣式 */
.message-list::-webkit-scrollbar {
  width: 6px;
}

.message-list::-webkit-scrollbar-track {
  background: transparent;
}

.message-list::-webkit-scrollbar-thumb {
  background: var(--color-border);
  border-radius: 3px;
}

.message-list::-webkit-scrollbar-thumb:hover {
  background: var(--color-text-light);
}
</style>
