<template>
  <div class="discovery">
    <div class="page page--narrow">
      <PageHeader title="探索" subtitle="先看看對方是什麼樣的人，再決定" />

      <!-- 載入中 -->
      <HeartLoader
        v-if="discoveryStore.loading && !discoveryStore.currentCandidate"
        text="正在為你尋找附近的人..."
      />

      <!-- 錯誤訊息 -->
      <ErrorState
        v-else-if="discoveryStore.error && !isAnimating"
        title="無法載入候選人"
        :message="discoveryStore.error"
        @retry="loadCandidates"
      />

      <!-- 沒有候選人：有放寬建議時引導一鍵放寬，而非死路 -->
      <EmptyState
        v-else-if="!discoveryStore.hasCandidates"
        icon="search"
        :title="hasSuggestions ? '附近暫時沒有新朋友了' : '沒有更多候選人了'"
        :message="hasSuggestions ? '放寬一點條件，還有更多人等著認識你' : '請稍後再回來查看'"
      >
        <AnimatedButton
          v-for="(suggestion, index) in discoveryStore.expandSuggestions"
          :key="suggestion.type"
          :variant="index === 0 ? 'primary' : 'secondary'"
          :disabled="applyingSuggestion"
          @click="applySuggestion(suggestion)"
        >
          <Icon
            :name="suggestion.type === 'distance' ? 'location' : 'people'"
            size="sm"
            decorative
          />
          {{ formatSuggestion(suggestion) }}（+{{ suggestion.additional_candidates }} 位）
        </AnimatedButton>
        <div class="empty-secondary-actions">
          <!-- 跳過最後一位也能收回，不受是否還有候選人限制 -->
          <AnimatedButton
            v-if="discoveryStore.canRewind"
            variant="secondary"
            size="sm"
            :disabled="isAnimating"
            @click="handleRewind"
          >
            <Icon name="undo" size="sm" decorative />
            收回上一位
          </AnimatedButton>
          <AnimatedButton variant="secondary" size="sm" @click="loadCandidates">
            重新整理
          </AnimatedButton>
          <AnimatedButton variant="secondary" size="sm" @click="$router.push('/settings')">
            調整偏好
          </AnimatedButton>
        </div>
      </EmptyState>

      <!-- 候選人：一次一位，完整檔案直接攤開往下讀 -->
      <template v-else>
        <article
          :key="currentCandidate.user_id"
          class="candidate"
          :class="exitAction && `exit-${exitAction}`"
          :aria-label="currentCandidateAria"
        >
          <ProfileContent :user="currentCandidate">
            <template #identity-actions>
              <span v-if="currentCandidate.match_score" class="match-score">
                契合度 {{ Math.round(currentCandidate.match_score) }}%
              </span>
            </template>
          </ProfileContent>

          <button class="report-link" @click="handleOpenReportModal(currentCandidate)">
            <Icon name="flag" size="xs" decorative />
            舉報 {{ currentCandidate.display_name }}
          </button>
        </article>

        <!-- 鍵盤操作提示 -->
        <p class="keyboard-hint" aria-hidden="true">
          <span><kbd>←</kbd> 跳過</span>
          <span><kbd>→</kbd> 喜歡</span>
          <span><kbd>Backspace</kbd> 收回</span>
        </p>

        <!-- 操作列：固定在畫面底部，讀到哪裡都能決定 -->
        <div class="action-bar" role="group" aria-label="配對操作">
          <button
            class="action-btn"
            :disabled="isAnimating || !discoveryStore.canRewind"
            aria-label="收回上一位跳過的用戶"
            @click="handleRewind"
          >
            <span class="action-circle small"><Icon name="undo" size="sm" decorative /></span>
            收回
          </button>
          <button
            class="action-btn"
            :disabled="isAnimating"
            aria-label="跳過此用戶"
            @click="handlePass"
          >
            <span class="action-circle"><Icon name="close-outline" size="md" decorative /></span>
            跳過
          </button>
          <button
            class="action-btn like"
            :class="{ picked: exitAction === 'like' }"
            :disabled="isAnimating"
            aria-label="喜歡此用戶"
            @click="handleLike"
          >
            <span class="action-circle"><Icon name="heart" size="md" decorative /></span>
            喜歡
          </button>
        </div>
      </template>

      <!-- 喜歡的回饋：放在畫面中央而不是照片上，往下讀到哪裡按都看得到 -->
      <Transition name="like-mark" type="transition">
        <div v-if="exitAction === 'like'" class="like-mark" aria-hidden="true">
          <Icon name="heart" decorative />
        </div>
      </Transition>

      <!-- 螢幕閱讀器播報區域 -->
      <div aria-live="polite" class="sr-only" role="status">
        {{ srAnnouncement }}
      </div>

      <!-- 配對成功彈窗 -->
      <MatchModal
        :show="showMatchModal"
        :matched-user="discoveryStore.lastMatchedUser"
        @close="handleCloseMatchModal"
      />

      <!-- 舉報彈窗 -->
      <ReportModal
        :show="showReportModal"
        :reported-user="reportTarget"
        @close="handleCloseReportModal"
        @reported="handleReported"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onUnmounted, watch } from 'vue'
import { useMessage } from 'naive-ui'
import { useDiscoveryStore } from '@/stores/discovery'
import MatchModal from '@/components/MatchModal.vue'
import ProfileContent from '@/components/ProfileContent.vue'
import ReportModal from '@/components/ReportModal.vue'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import HeartLoader from '@/components/ui/HeartLoader.vue'
import Icon from '@/components/ui/Icon.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { logger } from '@/utils/logger'
import { formatDistance, isNearby } from '@/utils/distance'

const message = useMessage()
const discoveryStore = useDiscoveryStore()

// 螢幕閱讀器播報文字
const srAnnouncement = ref('')

// 動畫狀態
const isAnimating = ref(false)
const exitAction = ref('') // 正在退場的動作：'like' 或 'pass'，空字串代表沒有

// 配對成功彈窗
const showMatchModal = ref(false)

// 舉報彈窗
const showReportModal = ref(false)
const reportTarget = ref(null)

const currentCandidate = computed(() => discoveryStore.currentCandidate)
const hasSuggestions = computed(() => discoveryStore.expandSuggestions.length > 0)

// 換人時回到頂端，並先載好下一位的首圖，避免切換時閃白
watch(
  () => currentCandidate.value?.user_id,
  (id, previousId) => {
    if (previousId) window.scrollTo({ top: 0 })
    const nextPhoto = discoveryStore.candidates[1]?.photos?.[0]
    if (nextPhoto) new Image().src = nextPhoto
  }
)

// 當前候選人的 aria-label
const currentCandidateAria = computed(() => {
  const c = discoveryStore.currentCandidate
  if (!c) return '沒有候選人'
  const parts = [`候選人：${c.display_name}，${c.age}歲`]
  if (c.distance_km != null) {
    parts.push(isNearby(c.distance_km) ? '就在附近' : `距離${formatDistance(c.distance_km)}`)
  }
  if (c.match_score) parts.push(`配對分數${c.match_score}%`)
  parts.push('按左方向鍵跳過，右方向鍵喜歡')
  return parts.join('，')
})

/**
 * 播報螢幕閱讀器訊息
 */
const announce = (text) => {
  // 先清空再設值，確保相同文字也能重新播報
  srAnnouncement.value = ''
  nextTick(() => {
    srAnnouncement.value = text
  })
}

/**
 * 鍵盤事件處理
 */
const handleKeydown = (event) => {
  // 在輸入框內不攔截方向鍵
  const tag = event.target.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || event.target.isContentEditable) return

  if (isAnimating.value) return

  // 彈窗開啟時快捷鍵不作用於底下的候選人
  if (showMatchModal.value || showReportModal.value) return

  // 收回不依賴 currentCandidate：跳過最後一張卡（空池）也能收回
  if (event.key === 'Backspace') {
    event.preventDefault()
    handleRewind()
    return
  }

  if (!discoveryStore.currentCandidate) return

  switch (event.key) {
    case 'ArrowLeft':
      event.preventDefault()
      handlePass()
      if (isAnimating.value) announce('已跳過')
      break
    case 'ArrowRight':
      event.preventDefault()
      handleLike()
      if (isAnimating.value) announce('已喜歡')
      break
  }
}

/**
 * 載入候選人列表
 */
const loadCandidates = async () => {
  try {
    await discoveryStore.browseCandidates(20)
    // 空池時才查放寬建議（失敗由 store 吞掉，不影響空池畫面）
    if (!discoveryStore.hasCandidates) {
      await discoveryStore.fetchExpandSuggestions()
    }
  } catch (error) {
    logger.error('載入候選人失敗:', error)
  }
}

// 放寬建議
const applyingSuggestion = ref(false)

/**
 * 放寬建議的按鈕文案
 * @param {{ type: 'distance' | 'age' }} suggestion
 */
const formatSuggestion = (suggestion) => {
  if (suggestion.type === 'distance') {
    return `距離放寬到 ${suggestion.suggested_max_distance_km} 公里`
  }
  return `年齡放寬到 ${suggestion.suggested_min_age}–${suggestion.suggested_max_age} 歲`
}

const applySuggestion = async (suggestion) => {
  if (applyingSuggestion.value) return
  applyingSuggestion.value = true
  try {
    await discoveryStore.applyExpandSuggestion(suggestion)
    message.success(`已${formatSuggestion(suggestion)}`)
    // 放寬後仍是空池 → 再查一次還能不能放寬
    if (!discoveryStore.hasCandidates) {
      await discoveryStore.fetchExpandSuggestions()
    }
  } catch (error) {
    logger.error('套用放寬建議失敗:', error)
    message.error(discoveryStore.error || '更新偏好失敗，請稍後再試')
  } finally {
    applyingSuggestion.value = false
  }
}

// 安全逾時：比下方 CSS 的退場動畫（喜歡 0.5s、跳過 0.2s）多留一點緩衝
const EXIT_TIMEOUT_MS = { like: 650, pass: 300 }

/**
 * 等待退場動畫完成
 */
const waitForExitAnimation = (action) => {
  return new Promise((resolve) => {
    const card = document.querySelector('.candidate')
    if (!card) return resolve()

    const cleanup = () => {
      card.removeEventListener('animationend', onEnd)
      clearTimeout(timer)
      resolve()
    }
    const onEnd = () => cleanup()
    card.addEventListener('animationend', onEnd, { once: true })
    const timer = setTimeout(cleanup, EXIT_TIMEOUT_MS[action])
  })
}

/**
 * 統一處理喜歡／跳過：播退場動畫並送出請求
 */
const handleCardAction = async (action, apiCall) => {
  if (!discoveryStore.currentCandidate || isAnimating.value) return

  isAnimating.value = true
  const userId = discoveryStore.currentCandidate.user_id

  // 動畫與 API 同時進行
  exitAction.value = action
  let failure = null
  const [, result] = await Promise.all([
    waitForExitAnimation(action),
    apiCall(userId).catch((error) => {
      failure = error
      return null
    })
  ])

  if (failure) {
    logger.error('操作失敗:', failure)
    message.error(discoveryStore.error || '操作失敗，請稍後再試')
    // 動作錯誤不留在 store.error：那是「載入失敗」畫面用的，留著會讓整個卡堆被錯誤畫面取代
    discoveryStore.clearError()

    // 400／404 代表這張卡已失效（已喜歡過、對方已不可見），照樣移除；
    // 其餘（每日上限、網路、伺服器錯誤）動作並未成立，卡片放回原位
    const status = failure.response?.status
    if (status !== 400 && status !== 404) {
      exitAction.value = ''
      isAnimating.value = false
      return
    }
  }

  // 動畫播完 + API 完成後，才移除卡片並晉升下一張（指名移除：期間卡堆可能已重新載入）
  discoveryStore.removeCandidate(userId)
  exitAction.value = ''

  if (result?.is_match) {
    showMatchModal.value = true
  }

  if (discoveryStore.candidates.length < 5) {
    loadCandidates()
  }

  isAnimating.value = false
}

// isAnimating 已防止重複執行，不需額外 throttle
const handleLike = () => handleCardAction('like', (uid) => discoveryStore.likeUser(uid))
const handlePass = () => handleCardAction('pass', (uid) => discoveryStore.passUser(uid))

/**
 * 收回上一位跳過的用戶（Rewind）
 * 只支援撤銷跳過：喜歡可能已觸發配對與通知，不可撤銷
 */
const handleRewind = async () => {
  if (isAnimating.value || !discoveryStore.canRewind) return

  isAnimating.value = true
  try {
    const card = await discoveryStore.rewindLastPass()
    if (card) {
      announce(`已收回 ${card.display_name}`)
      message.success(`已收回 ${card.display_name}`)
    }
  } catch (error) {
    logger.error('收回失敗:', error)
    message.error(discoveryStore.error || '收回失敗，請稍後再試')
    discoveryStore.clearError()
  } finally {
    isAnimating.value = false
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
 * 開啟舉報彈窗
 */
const handleOpenReportModal = (candidate) => {
  reportTarget.value = candidate
  showReportModal.value = true
}

/**
 * 關閉舉報彈窗
 */
const handleCloseReportModal = () => {
  showReportModal.value = false
  reportTarget.value = null
}

/**
 * 舉報成功處理
 */
const handleReported = () => {
  // 舉報成功後，自動跳過該用戶
  if (discoveryStore.currentCandidate) {
    handlePass()
  }
}

// 綁定全域事件監聽器
onMounted(async () => {
  document.addEventListener('keydown', handleKeydown)
  await loadCandidates()
})

onUnmounted(() => {
  document.removeEventListener('keydown', handleKeydown)
})
</script>

<style scoped>
/* 喜歡的退場會滑出畫面：裁切放在全寬的外層，卡片才不會在內容欄邊緣被切掉 */
.discovery {
  overflow-x: clip;
}

.discovery > .page {
  padding-bottom: 0;
}

.candidate {
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-card);
  overflow: hidden;
  animation: candidate-enter 0.3s var(--easing-out);
}

@keyframes candidate-enter {
  from {
    opacity: 0;
    transform: translateY(16px);
  }
}

/* 喜歡：先讓愛心跳出來，卡片再往右離開 */
.candidate.exit-like {
  animation: exit-like 0.3s 0.2s var(--easing-in) forwards;
}

/* 跳過：安靜地淡出，馬上換下一位 */
.candidate.exit-pass {
  animation: exit-pass 0.2s var(--easing-in) forwards;
}

@keyframes exit-like {
  60% {
    opacity: 1;
  }
  to {
    opacity: 0;
    transform: translateX(70%);
  }
}

@keyframes exit-pass {
  to {
    opacity: 0;
    transform: scale(0.97);
  }
}

.like-mark {
  position: fixed;
  inset: 0;
  z-index: var(--z-fixed);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-like);
  pointer-events: none;
  animation: like-pop 0.4s var(--easing-out);
}

.like-mark :deep(.n-icon) {
  font-size: 128px !important;
  filter: drop-shadow(0 0 2px #fff) drop-shadow(0 8px 24px var(--color-like-alpha-30));
}

.like-mark-leave-active {
  transition: opacity var(--duration-normal);
}

.like-mark-leave-to {
  opacity: 0;
}

@keyframes like-pop {
  0% {
    opacity: 0;
    transform: scale(0.5);
  }
  50% {
    opacity: 1;
    transform: scale(1.15);
  }
}

/* 減少動態效果時動畫會直接跳到結尾：讓愛心靜態停留一下，再換下一位 */
@media (prefers-reduced-motion: reduce) {
  .candidate.exit-like {
    animation-delay: 0.45s;
  }
}

.match-score {
  flex-shrink: 0;
  padding: 4px 12px;
  border-radius: var(--radius-full);
  background: var(--color-primary-100);
  color: var(--color-primary-800);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-bold);
}

.report-link {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-1);
  width: 100%;
  min-height: 48px;
  border: none;
  border-top: 1px solid var(--color-border-light);
  background: none;
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  cursor: pointer;
}

.report-link:hover {
  color: var(--color-danger);
}

.report-link:focus-visible {
  outline-offset: -3px;
}

.keyboard-hint {
  display: none;
  justify-content: center;
  gap: var(--space-4);
  margin-top: var(--space-4);
  font-size: 0.8125rem;
  color: var(--color-text-muted);
}

.keyboard-hint kbd {
  padding: 1px 6px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: var(--color-surface);
  font-family: inherit;
  font-size: var(--font-size-xs);
}

/* 有實體鍵盤的裝置才顯示快捷鍵 */
@media (hover: hover) and (min-width: 769px) {
  .keyboard-hint {
    display: flex;
  }
}

.action-bar {
  position: sticky;
  bottom: 0;
  z-index: 1;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  gap: var(--space-8);
  margin: 0 calc(-1 * var(--space-4));
  padding: var(--space-8) var(--space-4) calc(var(--space-3) + env(safe-area-inset-bottom, 0px));
  pointer-events: none;
}

/* 底色鋪滿整個畫面寬，卡片往右滑出內容欄時才不會從旁邊露出來 */
.action-bar::before {
  content: '';
  position: absolute;
  inset: 0 -50vw;
  z-index: -1;
  background: linear-gradient(to top, var(--color-background) 70%, rgba(255, 241, 242, 0));
}

.action-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-1);
  border: none;
  border-radius: var(--radius-md);
  background: none;
  color: var(--color-text-secondary);
  font-size: 0.8125rem;
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
  pointer-events: auto;
}

.action-circle {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 60px;
  height: 60px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-full);
  background: var(--color-surface);
  color: var(--color-text-secondary);
  box-shadow: var(--shadow-card);
  transition: transform var(--duration-normal) var(--easing-default);
}

.action-circle.small {
  width: 46px;
  height: 46px;
}

.action-btn.like {
  color: var(--color-like-strong);
}

.action-btn.like .action-circle {
  border-color: transparent;
  background: var(--color-like-gradient);
  color: #fff;
  box-shadow: 0 6px 16px var(--color-like-alpha-30);
}

.action-btn:hover:not(:disabled) .action-circle {
  transform: scale(1.06);
}

.action-btn:active:not(:disabled) .action-circle {
  transform: scale(0.95);
}

.action-btn:disabled {
  cursor: not-allowed;
}

/* 換人的短暫停用不變淡，免得按鈕每按一次就閃一下；請求真的慢了才變淡 */
.action-btn:disabled .action-circle {
  opacity: 0.5;
  transition: opacity var(--duration-normal) 0.7s;
}

.action-btn.picked .action-circle {
  animation: picked-pop 0.4s var(--easing-out);
}

@keyframes picked-pop {
  50% {
    transform: scale(1.15);
  }
}

.empty-secondary-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: var(--space-3);
  width: 100%;
}
</style>
