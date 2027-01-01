<!--
  LikesYou.vue
  誰喜歡我頁面 - 列出喜歡我但我尚未回應的用戶

  從這頁按喜歡必定觸發配對（對方已喜歡我），
  跳過則 24 小時內不再出現（與探索列表同一套規則）。
-->
<template>
  <div class="page page--wide">
    <PageHeader
      title="誰喜歡我"
      :count="discoveryStore.hasLikesYou ? discoveryStore.likesYou.length : null"
      subtitle="回喜歡就會立即配對成功"
    />

    <!-- 載入中 -->
    <div
      v-if="discoveryStore.likesYouLoading && discoveryStore.likesYou.length === 0"
      class="card-grid"
    >
      <SkeletonCard v-for="i in 4" :key="i" />
    </div>

    <!-- 錯誤訊息 -->
    <ErrorState
      v-else-if="discoveryStore.error"
      title="無法載入名單"
      :message="discoveryStore.error"
      @retry="loadLikesYou"
    />

    <!-- 空狀態 -->
    <EmptyState
      v-else-if="!discoveryStore.hasLikesYou"
      icon="heart-outline"
      title="還沒有人喜歡你"
      message="多去探索、完善你的個人檔案，讓更多人認識你！已配對的對象請到配對列表查看。"
    >
      <AnimatedButton @click="$router.push('/discovery')">開始探索</AnimatedButton>
      <AnimatedButton variant="secondary" @click="$router.push('/matches')">
        查看配對列表
      </AnimatedButton>
    </EmptyState>

    <!-- 喜歡我的人列表 -->
    <div v-else class="card-grid">
      <PersonCard
        v-for="liker in discoveryStore.likesYou"
        :key="liker.user_id"
        :person="liker"
        @open="openUserDetail(liker)"
      >
        <template #actions>
          <AnimatedButton
            variant="like"
            size="sm"
            :aria-label="`喜歡 ${liker.display_name}，將立即配對成功`"
            :disabled="actingUserId === liker.user_id"
            @click="handleLikeBack(liker)"
          >
            <Icon name="heart" size="sm" decorative />
            喜歡
          </AnimatedButton>
          <AnimatedButton
            variant="secondary"
            size="sm"
            :aria-label="`跳過 ${liker.display_name}`"
            :disabled="actingUserId === liker.user_id"
            @click="handlePass(liker)"
          >
            跳過
          </AnimatedButton>
        </template>
      </PersonCard>
    </div>

    <!-- 配對成功彈窗 -->
    <MatchModal
      :show="showMatchModal"
      :matched-user="discoveryStore.lastMatchedUser"
      @close="handleCloseMatchModal"
    />

    <!-- 用戶詳情彈窗 -->
    <UserDetailModal :show="showUserDetail" :user="selectedUser || {}" @close="closeUserDetail" />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMessage } from 'naive-ui'
import { useDiscoveryStore } from '@/stores/discovery'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import Icon from '@/components/ui/Icon.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import SkeletonCard from '@/components/ui/SkeletonCard.vue'
import MatchModal from '@/components/MatchModal.vue'
import PersonCard from '@/components/PersonCard.vue'
import UserDetailModal from '@/components/UserDetailModal.vue'
import { logger } from '@/utils/logger'

const message = useMessage()
const discoveryStore = useDiscoveryStore()

// 操作中的用戶 ID（防止同一張卡重複點擊）
const actingUserId = ref(null)

// 配對成功彈窗
const showMatchModal = ref(false)

// 用戶詳情 Modal 狀態
const showUserDetail = ref(false)
const selectedUser = ref(null)

/**
 * 載入誰喜歡我列表
 */
const loadLikesYou = async () => {
  try {
    await discoveryStore.fetchLikesYou()
  } catch (error) {
    logger.error('載入誰喜歡我列表失敗:', error)
  }
}

/**
 * 回喜歡（對方已喜歡我，必定觸發配對）
 */
const handleLikeBack = async (liker) => {
  if (actingUserId.value) return
  actingUserId.value = liker.user_id
  try {
    const result = await discoveryStore.likeUser(liker.user_id, liker)
    discoveryStore.removeFromLikesYou(liker.user_id)
    if (result?.is_match) {
      showMatchModal.value = true
    }
  } catch (error) {
    logger.error('回喜歡失敗:', error)
    message.error(discoveryStore.error || '操作失敗，請稍後再試')
  } finally {
    actingUserId.value = null
  }
}

/**
 * 跳過（24 小時內不再出現，與探索列表同一套規則）
 */
const handlePass = async (liker) => {
  if (actingUserId.value) return
  actingUserId.value = liker.user_id
  try {
    await discoveryStore.passUser(liker.user_id)
    discoveryStore.removeFromLikesYou(liker.user_id)
  } catch (error) {
    logger.error('跳過失敗:', error)
    message.error(discoveryStore.error || '操作失敗，請稍後再試')
  } finally {
    actingUserId.value = null
  }
}

/**
 * 關閉配對成功彈窗
 */
const handleCloseMatchModal = () => {
  showMatchModal.value = false
  discoveryStore.clearLastMatch()
}

/**
 * 開啟用戶詳情 Modal
 */
const openUserDetail = (liker) => {
  selectedUser.value = liker
  showUserDetail.value = true
}

/**
 * 關閉用戶詳情 Modal
 */
const closeUserDetail = () => {
  showUserDetail.value = false
  selectedUser.value = null
}

onMounted(() => {
  loadLikesYou()
})
</script>
