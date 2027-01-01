<template>
  <div class="page">
    <PageHeader title="訊息" />

    <!-- WebSocket 連接狀態 -->
    <InlineAlert v-if="!wsStore.isConnected && !chatStore.loading" tone="warning" class="ws-alert">
      即時連線已中斷，正在重新連接...
    </InlineAlert>

    <!-- 載入中 -->
    <div v-if="chatStore.loading" class="list-card">
      <SkeletonListItem v-for="i in 5" :key="i" />
    </div>

    <!-- 空狀態 -->
    <EmptyState
      v-else-if="chatStore.conversations.length === 0"
      icon="chatbubbles"
      title="還沒有對話"
      message="開始探索並配對來開啟對話！"
    >
      <AnimatedButton @click="goToDiscovery">開始探索</AnimatedButton>
    </EmptyState>

    <!-- 對話列表 -->
    <div v-else class="list-card">
      <div
        v-for="conversation in chatStore.conversations"
        :key="conversation.match_id"
        class="list-row"
        role="button"
        tabindex="0"
        @click="openChat(conversation.match_id)"
        @keydown.enter="openChat(conversation.match_id)"
      >
        <!-- 用戶頭像 -->
        <n-badge :value="conversation.unread_count" :max="99" :show="conversation.unread_count > 0">
          <n-avatar
            :src="conversation.other_user_avatar_thumb || conversation.other_user_avatar"
            :fallback-src="defaultAvatar"
            :size="52"
            round
            object-fit="cover"
          />
        </n-badge>

        <!-- 對話資訊 -->
        <div class="conversation-info">
          <div class="conversation-header">
            <span class="user-name">{{ conversation.other_user_name }}</span>
            <span v-if="conversation.last_message" class="message-time">
              {{ formatTime(conversation.last_message.sent_at) }}
            </span>
          </div>
          <p
            v-if="conversation.last_message"
            class="last-message"
            :class="{ unread: conversation.unread_count > 0 }"
          >
            {{ getMessagePreview(conversation.last_message) }}
          </p>
          <p v-else class="no-message">開始聊天吧！</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { NBadge, NAvatar, useMessage } from 'naive-ui'
import { useChatStore } from '@/stores/chat'
import { useUserStore } from '@/stores/user'
import { useWebSocketStore } from '@/stores/websocket'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import SkeletonListItem from '@/components/ui/SkeletonListItem.vue'
import { safeFormatDate } from '@/utils/dateFormat'
import { logger } from '@/utils/logger'

const router = useRouter()
const message = useMessage()
const chatStore = useChatStore()
const userStore = useUserStore()
const wsStore = useWebSocketStore()

const defaultAvatar = '/default-avatar.svg'

// 前往探索頁面
const goToDiscovery = () => {
  router.push('/discovery')
}

// 開啟聊天視窗
const openChat = (matchId) => {
  router.push(`/messages/${matchId}`)
}

// 格式化時間
// 使用共享的工具函數
const formatTime = safeFormatDate

// 獲取訊息預覽
const getMessagePreview = (message) => {
  if (!message) return ''

  const isOwn = message.sender_id === userStore.user?.id
  const prefix = isOwn ? '你: ' : ''

  // 處理圖片訊息
  if (message.message_type === 'IMAGE') {
    return prefix + '[圖片]'
  }

  // 處理 GIF 訊息
  if (message.message_type === 'GIF') {
    return prefix + '[GIF]'
  }

  // 處理文字訊息
  const maxLength = 50
  const content = message.content || ''

  if (content.length > maxLength) {
    return prefix + content.substring(0, maxLength) + '...'
  }

  return prefix + content
}

onMounted(async () => {
  try {
    // 載入對話列表
    // WebSocket 由 App.vue 統一管理，這裡不需要初始化
    await chatStore.fetchConversations()
  } catch (error) {
    message.error('載入對話列表失敗')
    logger.error('載入對話列表失敗:', error)
  }
})
</script>

<style scoped>
.ws-alert {
  margin-bottom: var(--space-4);
}

.conversation-info {
  flex: 1;
  min-width: 0;
}

.conversation-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-3);
}

.user-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-bold);
}

.message-time {
  flex-shrink: 0;
  font-size: 0.8125rem;
  color: var(--color-text-muted);
}

.last-message {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-muted);
}

.last-message.unread {
  color: var(--color-text-primary);
  font-weight: var(--font-weight-semibold);
}

.no-message {
  color: var(--color-primary-700);
}
</style>
