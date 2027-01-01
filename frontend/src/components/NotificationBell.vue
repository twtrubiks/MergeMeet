<!--
  NotificationBell.vue
  通知鈴鐺組件 - 下拉式通知列表

  ========== 實作三種通知類型 ==========
  1. notification_message - 新訊息通知
  2. notification_match - 新配對通知
  3. notification_liked - 有人喜歡你通知
  圖示與色調見 utils/notificationDisplay.js
  ========================================
-->
<template>
  <n-popover
    trigger="click"
    placement="bottom-end"
    :show="showDropdown"
    :style="{ maxWidth: '360px' }"
    @update:show="showDropdown = $event"
  >
    <template #trigger>
      <n-badge
        :value="notificationStore.unreadCount"
        :max="99"
        :show="notificationStore.unreadCount > 0"
        :offset="[-10, 10]"
      >
        <n-button
          text
          class="bell-button"
          :aria-label="
            notificationStore.unreadCount > 0
              ? `通知，${notificationStore.unreadCount} 則未讀`
              : '通知'
          "
        >
          <template #icon>
            <n-icon size="24"><Notifications /></n-icon>
          </template>
        </n-button>
      </n-badge>
    </template>

    <div class="notification-dropdown">
      <!-- 標題列 -->
      <div class="notification-header">
        <span class="header-title">通知</span>
        <n-button
          v-if="notificationStore.unreadCount > 0"
          text
          type="primary"
          size="small"
          @click="markAllRead"
        >
          全部已讀
        </n-button>
      </div>

      <!-- 通知列表 -->
      <div class="notification-list">
        <!-- 空狀態 -->
        <div v-if="notificationStore.recentNotifications.length === 0" class="empty-state">
          <n-icon size="48" :depth="3"><NotificationsOff /></n-icon>
          <span>暫無通知</span>
        </div>

        <!-- 通知項目 -->
        <div
          v-for="notification in notificationStore.recentNotifications"
          :key="notification.id"
          class="list-row"
          :class="{ unread: !notification.read }"
          role="button"
          tabindex="0"
          @click="handleNotificationClick(notification)"
          @keydown.enter="handleNotificationClick(notification)"
        >
          <!-- 通知圖示 -->
          <NotificationIcon :type="notification.type" />

          <!-- 通知內容 -->
          <div class="notification-content">
            <div class="notification-title">{{ notification.title }}</div>
            <div class="notification-preview">{{ notification.content }}</div>
            <div class="notification-time">{{ formatTime(notification.createdAt) }}</div>
          </div>

          <!-- 未讀指示點 -->
          <div v-if="!notification.read" class="unread-dot"></div>
        </div>
      </div>

      <!-- 查看全部連結 -->
      <div class="view-all">
        <router-link to="/notifications" class="text-link" @click="showDropdown = false">
          查看全部通知
        </router-link>
      </div>
    </div>
  </n-popover>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { NPopover, NBadge, NButton, NIcon } from 'naive-ui'
import { Notifications, NotificationsOff } from '@vicons/ionicons5'
import { useNotificationStore, NotificationType } from '@/stores/notification'
import NotificationIcon from '@/components/ui/NotificationIcon.vue'

const router = useRouter()
const notificationStore = useNotificationStore()

// State
const showDropdown = ref(false)

/**
 * 處理通知點擊
 * @param {object} notification - 通知物件
 */
const handleNotificationClick = async (notification) => {
  // 標記為已讀（API 通知使用 API 方法，即時通知使用本地方法）
  if (notification.fromAPI) {
    try {
      await notificationStore.markAsReadAPI(notification.id)
    } catch (error) {
      console.error('Failed to mark notification as read:', error)
    }
  } else {
    notificationStore.markAsRead(notification.id)
  }

  // 關閉下拉選單
  showDropdown.value = false

  // 根據通知類型導航到對應頁面
  // 注意：API 通知的 data 結構使用 snake_case (match_id)，WebSocket 通知使用 camelCase (matchId)
  const matchId = notification.data?.matchId || notification.data?.match_id

  switch (notification.type) {
    case NotificationType.NEW_MESSAGE:
      // 【通知類型 1】新訊息 → 導航到聊天頁面
      if (matchId) {
        router.push(`/messages/${matchId}`)
      } else {
        router.push('/messages')
      }
      break

    case NotificationType.NEW_MATCH:
      // 【通知類型 2】新配對 → 導航到聊天頁面（開始對話）
      if (matchId) {
        router.push(`/messages/${matchId}`)
      } else {
        router.push('/matches')
      }
      break

    case NotificationType.SOMEONE_LIKED_YOU:
      // 【通知類型 3】有人喜歡你 → 導航到誰喜歡我頁面
      router.push('/likes-you')
      break

    default:
      router.push('/messages')
  }
}

/**
 * 標記全部已讀（呼叫 API）
 */
const markAllRead = async () => {
  try {
    await notificationStore.markAllAsReadAPI()
  } catch (error) {
    console.error('Failed to mark all notifications as read:', error)
    // 降級：使用本地方法
    notificationStore.markAllAsRead()
  }
}

/**
 * 格式化時間（相對時間）
 * @param {Date|string} timestamp - 時間戳
 * @returns {string} 格式化後的時間字串
 */
const formatTime = (timestamp) => {
  if (!timestamp) return ''

  const date = new Date(timestamp)
  const now = new Date()
  const diffMs = now - date
  const diffMins = Math.floor(diffMs / 60000)
  const diffHours = Math.floor(diffMs / 3600000)
  const diffDays = Math.floor(diffMs / 86400000)

  if (diffMins < 1) {
    return '剛剛'
  } else if (diffMins < 60) {
    return `${diffMins} 分鐘前`
  } else if (diffHours < 24) {
    return `${diffHours} 小時前`
  } else if (diffDays < 7) {
    return `${diffDays} 天前`
  } else {
    return date.toLocaleDateString('zh-TW')
  }
}
</script>

<style scoped>
.bell-button {
  min-width: var(--touch-target-min);
  min-height: var(--touch-target-min);
  color: var(--color-text-secondary);
}

.bell-button:hover {
  color: var(--color-primary-700);
}

.notification-dropdown {
  display: flex;
  flex-direction: column;
  width: 320px;
  max-width: calc(100vw - var(--space-8));
  margin: calc(-1 * var(--space-2)) calc(-1 * var(--space-3));
}

.notification-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-3) var(--space-4);
  border-bottom: 1px solid var(--color-border-light);
}

.header-title {
  font-weight: var(--font-weight-bold);
  font-size: var(--font-size-base);
}

.notification-list {
  overflow-y: auto;
  max-height: 340px;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-10) var(--space-5);
  color: var(--color-text-muted);
}

.list-row {
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
}

.notification-content {
  flex: 1;
  min-width: 0;
}

.notification-title {
  font-weight: var(--font-weight-semibold);
  font-size: var(--font-size-sm);
}

.notification-preview {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.8125rem;
  color: var(--color-text-muted);
}

.notification-time {
  font-size: var(--font-size-xs);
  color: var(--color-text-muted);
}

.unread-dot {
  flex-shrink: 0;
  width: 8px;
  height: 8px;
  border-radius: var(--radius-full);
  background-color: var(--color-primary-600);
}

.view-all {
  padding: var(--space-3) var(--space-4);
  border-top: 1px solid var(--color-border-light);
  text-align: center;
  font-size: var(--font-size-sm);
}
</style>
