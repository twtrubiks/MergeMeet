<template>
  <div class="page">
    <PageHeader title="通知">
      <template v-if="notificationStore.unreadCount > 0" #actions>
        <AnimatedButton
          variant="secondary"
          size="sm"
          :loading="markingAllRead"
          @click="handleMarkAllRead"
        >
          全部標記已讀
        </AnimatedButton>
      </template>
    </PageHeader>

    <!-- 載入中 -->
    <div v-if="loading && notifications.length === 0" class="list-card">
      <SkeletonListItem v-for="i in 5" :key="i" />
    </div>

    <!-- 空狀態 -->
    <EmptyState
      v-else-if="notifications.length === 0"
      icon="bell"
      title="暫無通知"
      message="新訊息和新配對會出現在這裡"
    />

    <!-- 通知列表 -->
    <template v-else>
      <div class="list-card">
        <div
          v-for="notification in notifications"
          :key="notification.id"
          class="list-row"
          :class="{ unread: !notification.read }"
          role="button"
          tabindex="0"
          @click="handleNotificationClick(notification)"
          @keydown.enter.self="handleNotificationClick(notification)"
        >
          <NotificationIcon :type="notification.type" />

          <div class="notification-content">
            <p class="notification-title">
              {{ notification.title }}
              <span v-if="!notification.read" class="sr-only">（未讀）</span>
            </p>
            <p class="notification-body">{{ notification.content }}</p>
            <p class="notification-time">{{ formatTime(notification.createdAt) }}</p>
          </div>

          <button
            class="icon-btn"
            title="刪除"
            aria-label="刪除此通知"
            @click.stop="handleDelete(notification.id)"
          >
            <Icon name="trash" size="sm" decorative />
          </button>
        </div>
      </div>

      <!-- 載入更多 -->
      <div v-if="hasMore" class="load-more">
        <AnimatedButton variant="secondary" :loading="loadingMore" @click="loadMore">
          載入更多
        </AnimatedButton>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useNotificationStore, NotificationType } from '@/stores/notification'
import { logger } from '@/utils/logger'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import Icon from '@/components/ui/Icon.vue'
import NotificationIcon from '@/components/ui/NotificationIcon.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import SkeletonListItem from '@/components/ui/SkeletonListItem.vue'

const router = useRouter()
const notificationStore = useNotificationStore()

// State
const loading = ref(false)
const loadingMore = ref(false)
const markingAllRead = ref(false)
const currentPage = ref(0)
const pageSize = 20
const hasMore = ref(true)
const totalCount = ref(0)

// Computed
const notifications = computed(() => notificationStore.notifications)

/**
 * 格式化時間
 * @param {Date|string} timestamp - 時間戳
 */
const formatTime = (timestamp) => {
  if (!timestamp) return ''

  const date = new Date(timestamp)
  const now = new Date()
  const diffMs = now - date
  const diffMins = Math.floor(diffMs / 60000)
  const diffHours = Math.floor(diffMs / 3600000)
  const diffDays = Math.floor(diffMs / 86400000)

  if (diffMins < 1) return '剛剛'
  if (diffMins < 60) return `${diffMins} 分鐘前`
  if (diffHours < 24) return `${diffHours} 小時前`
  if (diffDays < 7) return `${diffDays} 天前`
  return date.toLocaleDateString('zh-TW')
}

/**
 * 載入通知
 * @param {boolean} isLoadMore - 是否為載入更多
 */
const loadNotifications = async (isLoadMore = false) => {
  if (isLoadMore) {
    loadingMore.value = true
  } else {
    loading.value = true
  }

  try {
    const result = await notificationStore.fetchNotifications({
      limit: pageSize,
      offset: currentPage.value * pageSize
    })

    totalCount.value = result.total || 0
    hasMore.value = result.notifications.length === pageSize

    logger.debug('[Notifications] Loaded:', result.notifications.length)
  } catch (error) {
    logger.error('[Notifications] Failed to load:', error)
  } finally {
    loading.value = false
    loadingMore.value = false
  }
}

/**
 * 載入更多
 */
const loadMore = async () => {
  currentPage.value++
  await loadNotifications(true)
}

/**
 * 點擊通知
 * @param {object} notification - 通知物件
 */
const handleNotificationClick = async (notification) => {
  // 標記為已讀
  if (!notification.read) {
    try {
      if (notification.fromAPI) {
        await notificationStore.markAsReadAPI(notification.id)
      } else {
        notificationStore.markAsRead(notification.id)
      }
    } catch (error) {
      logger.error('[Notifications] Failed to mark as read:', error)
    }
  }

  // 根據通知類型導航
  const matchId = notification.data?.matchId || notification.data?.match_id

  switch (notification.type) {
    case NotificationType.NEW_MESSAGE:
      if (matchId) {
        router.push(`/messages/${matchId}`)
      } else {
        router.push('/messages')
      }
      break

    case NotificationType.NEW_MATCH:
      if (matchId) {
        router.push(`/messages/${matchId}`)
      } else {
        router.push('/matches')
      }
      break

    case NotificationType.SOMEONE_LIKED_YOU:
      router.push('/likes-you')
      break

    default:
      router.push('/messages')
  }
}

/**
 * 全部標記已讀
 */
const handleMarkAllRead = async () => {
  markingAllRead.value = true
  try {
    await notificationStore.markAllAsReadAPI()
    logger.debug('[Notifications] Marked all as read')
  } catch (error) {
    logger.error('[Notifications] Failed to mark all as read:', error)
  } finally {
    markingAllRead.value = false
  }
}

/**
 * 刪除通知
 * @param {string} notificationId - 通知 ID
 */
const handleDelete = async (notificationId) => {
  try {
    await notificationStore.deleteNotificationAPI(notificationId)
    logger.debug('[Notifications] Deleted:', notificationId)
  } catch (error) {
    logger.error('[Notifications] Failed to delete:', error)
  }
}

// Lifecycle
onMounted(() => {
  loadNotifications()
})
</script>

<style scoped>
.notification-content {
  flex: 1;
  min-width: 0;
}

.notification-title {
  font-weight: var(--font-weight-bold);
}

.notification-body {
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}

.notification-time {
  margin-top: 2px;
  font-size: 0.8125rem;
  color: var(--color-text-muted);
}

.load-more {
  margin-top: var(--space-5);
  text-align: center;
}
</style>
