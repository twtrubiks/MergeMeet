<template>
  <div class="page page--wide">
    <PageHeader
      title="我的配對"
      :count="discoveryStore.hasMatches ? discoveryStore.matches.length : null"
    />

    <!-- 載入中 -->
    <div v-if="discoveryStore.loading && discoveryStore.matches.length === 0" class="card-grid">
      <SkeletonCard v-for="i in 4" :key="i" />
    </div>

    <!-- 錯誤訊息 -->
    <ErrorState
      v-else-if="discoveryStore.error"
      title="無法載入配對"
      :message="discoveryStore.error"
      @retry="loadMatches"
    />

    <!-- 空狀態 -->
    <EmptyState
      v-else-if="!discoveryStore.hasMatches"
      icon="heart-outline"
      title="還沒有配對"
      message="開始探索並喜歡其他用戶來建立配對！"
    >
      <AnimatedButton @click="$router.push('/discovery')">開始探索</AnimatedButton>
    </EmptyState>

    <!-- 配對列表 -->
    <div v-else class="card-grid">
      <PersonCard
        v-for="match in discoveryStore.matches"
        :key="match.match_id"
        :person="match.matched_user"
        :is-new="isNewMatch(match.matched_at)"
        @open="openUserDetail(match)"
      >
        <template #meta>
          <span>{{ formatDate(match.matched_at) }}配對</span>
        </template>
        <template #actions>
          <AnimatedButton
            size="sm"
            :aria-label="`與 ${match.matched_user.display_name} 聊天`"
            @click="openChat(match.match_id)"
          >
            <Icon name="chat" size="sm" decorative />
            聊天
          </AnimatedButton>
          <button
            class="icon-btn"
            title="取消配對"
            :aria-label="`取消與 ${match.matched_user.display_name} 的配對`"
            @click="showUnmatchConfirm(match)"
          >
            <Icon name="heart-dislike" size="sm" decorative />
          </button>
        </template>
      </PersonCard>
    </div>

    <!-- 用戶詳情彈窗 -->
    <UserDetailModal :show="showUserDetail" :user="selectedUser || {}" @close="closeUserDetail" />

    <!-- 取消配對確認彈窗 -->
    <ConfirmDialog
      :show="!!unmatchTarget"
      title="確定要取消配對？"
      :message="`此操作無法復原，您將不再能與 ${unmatchTarget?.matched_user.display_name} 聊天。`"
      confirm-text="取消配對"
      danger
      :loading="isUnmatching"
      @confirm="confirmUnmatch"
      @cancel="cancelUnmatch"
    />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useMessage } from 'naive-ui'
import { useDiscoveryStore } from '@/stores/discovery'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import ConfirmDialog from '@/components/ui/ConfirmDialog.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import Icon from '@/components/ui/Icon.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import SkeletonCard from '@/components/ui/SkeletonCard.vue'
import PersonCard from '@/components/PersonCard.vue'
import UserDetailModal from '@/components/UserDetailModal.vue'
import { formatMatchDate } from '@/utils/dateFormat'
import { logger } from '@/utils/logger'

const router = useRouter()
const discoveryStore = useDiscoveryStore()
const message = useMessage()

const unmatchTarget = ref(null)
const isUnmatching = ref(false)

// 用戶詳情 Modal 狀態
const showUserDetail = ref(false)
const selectedUser = ref(null)

/**
 * 開啟用戶詳情 Modal
 */
const openUserDetail = (match) => {
  selectedUser.value = match.matched_user
  showUserDetail.value = true
}

/**
 * 關閉用戶詳情 Modal
 */
const closeUserDetail = () => {
  showUserDetail.value = false
  selectedUser.value = null
}

/**
 * 格式化日期顯示
 * 使用共享的工具函數
 */
const formatDate = formatMatchDate

/**
 * 判斷是否為新配對（24小時內）
 */
const isNewMatch = (matchedAt) => {
  const matchDate = new Date(matchedAt)
  const now = new Date()
  const diffInHours = (now - matchDate) / (1000 * 60 * 60)
  return diffInHours < 24
}

/**
 * 載入配對列表
 */
const loadMatches = async () => {
  try {
    await discoveryStore.fetchMatches()
  } catch (error) {
    logger.error('載入配對列表失敗:', error)
  }
}

/**
 * 開啟聊天室
 */
const openChat = (matchId) => {
  router.push(`/messages/${matchId}`)
}

/**
 * 顯示取消配對確認彈窗
 */
const showUnmatchConfirm = (match) => {
  unmatchTarget.value = match
}

/**
 * 取消取消配對操作
 */
const cancelUnmatch = () => {
  unmatchTarget.value = null
}

/**
 * 確認取消配對
 */
const confirmUnmatch = async () => {
  if (!unmatchTarget.value || isUnmatching.value) return

  isUnmatching.value = true

  try {
    await discoveryStore.unmatch(unmatchTarget.value.match_id)
    // 成功後才關閉彈窗和清空目標
    unmatchTarget.value = null
    message.success('已取消配對')
  } catch (error) {
    logger.error('取消配對失敗:', error)
    // 顯示用戶友好的錯誤訊息
    message.error('取消配對失敗，請稍後再試')
    // 保持彈窗打開,讓用戶可以重試
  } finally {
    isUnmatching.value = false
  }
}

onMounted(() => {
  loadMatches()
})
</script>
