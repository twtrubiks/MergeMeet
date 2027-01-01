<template>
  <div class="page page--narrow">
    <PageHeader
      title="封鎖名單"
      :count="safetyStore.hasBlockedUsers ? safetyStore.blockedUsers.length : null"
      back-to="/settings"
      back-label="返回設定"
    />

    <!-- 載入中 -->
    <HeartLoader
      v-if="safetyStore.loading && !safetyStore.hasBlockedUsers"
      text="載入封鎖名單..."
    />

    <!-- 錯誤訊息 -->
    <ErrorState
      v-else-if="safetyStore.error"
      title="無法載入封鎖名單"
      :message="safetyStore.error"
      @retry="loadBlockedUsers"
    />

    <!-- 空狀態 -->
    <EmptyState
      v-else-if="!safetyStore.hasBlockedUsers"
      icon="shield"
      title="沒有封鎖任何用戶"
      message="封鎖的用戶會出現在這裡"
    />

    <!-- 封鎖列表 -->
    <template v-else>
      <div v-for="blockedUser in safetyStore.blockedUsers" :key="blockedUser.id" class="card">
        <div class="blocked-row">
          <div class="blocked-info">
            <h2 class="blocked-name">{{ blockedUser.blocked_user_display_name }}</h2>
            <p class="blocked-date">封鎖於 {{ formatDate(blockedUser.created_at) }}</p>
          </div>
          <AnimatedButton
            variant="secondary"
            size="sm"
            :disabled="!!isUnblocking"
            :aria-label="`解除封鎖 ${blockedUser.blocked_user_display_name}`"
            @click="showUnblockConfirm(blockedUser)"
          >
            解除封鎖
          </AnimatedButton>
        </div>
        <p v-if="blockedUser.reason" class="blocked-reason">封鎖原因：{{ blockedUser.reason }}</p>
      </div>
    </template>

    <!-- 解除封鎖確認彈窗 -->
    <ConfirmDialog
      :show="!!unblockTarget"
      title="確定要解除封鎖？"
      message="解除封鎖後，此用戶可能會再次出現在您的探索頁面中。"
      confirm-text="解除封鎖"
      :loading="!!isUnblocking"
      @confirm="confirmUnblock"
      @cancel="cancelUnblock"
    />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useSafetyStore } from '@/stores/safety'
import { logger } from '@/utils/logger'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import ConfirmDialog from '@/components/ui/ConfirmDialog.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import HeartLoader from '@/components/ui/HeartLoader.vue'
import PageHeader from '@/components/ui/PageHeader.vue'

const safetyStore = useSafetyStore()

const unblockTarget = ref(null)
const isUnblocking = ref(null)

/**
 * 格式化日期顯示
 */
const formatDate = (dateString) => {
  const date = new Date(dateString)
  return date.toLocaleDateString('zh-TW', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}

/**
 * 載入封鎖列表
 */
const loadBlockedUsers = async () => {
  try {
    await safetyStore.fetchBlockedUsers()
  } catch (error) {
    logger.error('載入封鎖列表失敗:', error)
  }
}

/**
 * 顯示解除封鎖確認彈窗
 */
const showUnblockConfirm = (blockedUser) => {
  unblockTarget.value = blockedUser
}

/**
 * 取消解除封鎖操作
 */
const cancelUnblock = () => {
  unblockTarget.value = null
}

/**
 * 確認解除封鎖
 */
const confirmUnblock = async () => {
  if (!unblockTarget.value || isUnblocking.value) return

  isUnblocking.value = unblockTarget.value.blocked_user_id

  try {
    await safetyStore.unblockUser(unblockTarget.value.blocked_user_id)
    unblockTarget.value = null
  } catch (error) {
    logger.error('解除封鎖失敗:', error)
  } finally {
    isUnblocking.value = null
  }
}

onMounted(() => {
  loadBlockedUsers()
})
</script>

<style scoped>
.blocked-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
}

.blocked-info {
  min-width: 0;
}

.blocked-name {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-bold);
  overflow-wrap: anywhere;
}

.blocked-date {
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
}

.blocked-reason {
  margin-top: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  overflow-wrap: anywhere;
}
</style>
