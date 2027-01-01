<template>
  <BaseModal :show="show" label="配對成功" :width="420" flush @close="handleClose">
    <template #backdrop>
      <!-- 慶祝粒子 -->
      <div class="confetti" aria-hidden="true">
        <span v-for="i in 20" :key="i" class="particle" :style="particleStyle(i)"></span>
      </div>
    </template>

    <!-- 全站唯一使用大面積濃色的地方：把情緒留給配對成功這一刻 -->
    <div class="celebration">
      <div v-if="matchedUser" class="user-avatar">
        <img
          v-if="matchedUser.photos?.length"
          :src="matchedUser.photos[0]"
          :alt="matchedUser.display_name"
        />
        <div v-else class="avatar-placeholder">{{ matchedUser.display_name?.[0] }}</div>
        <span class="heart-badge" aria-hidden="true"
          ><Icon name="heart" size="sm" decorative
        /></span>
      </div>
      <h2 class="title">配對成功！</h2>
      <p v-if="matchedUser" class="subtitle">你和 {{ matchedUser.display_name }} 互相喜歡</p>
    </div>

    <div class="details">
      <!-- 共同興趣（後端依瀏覽者計算，無共同興趣則不顯示） -->
      <div v-if="commonTags.length > 0" class="common-interests">
        <p>不知道聊什麼？你們都喜歡</p>
        <InterestTags :tags="commonTags" :more="hiddenCount" />
      </div>

      <AnimatedButton block @click="goToMatches">開始聊天</AnimatedButton>
      <AnimatedButton variant="secondary" block @click="handleClose">繼續探索</AnimatedButton>
    </div>
  </BaseModal>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import Icon from '@/components/ui/Icon.vue'
import InterestTags from '@/components/ui/InterestTags.vue'

// 彈窗最多顯示的共同興趣數
const MAX_COMMON_INTERESTS = 3

const props = defineProps({
  show: {
    type: Boolean,
    required: true
  },
  matchedUser: {
    type: Object,
    default: null
  }
})

const emit = defineEmits(['close'])
const router = useRouter()

const commonInterests = computed(() => props.matchedUser?.common_interests || [])
const commonTags = computed(() =>
  commonInterests.value.slice(0, MAX_COMMON_INTERESTS).map((name) => ({ name, common: true }))
)
const hiddenCount = computed(() => commonInterests.value.length - MAX_COMMON_INTERESTS)

const handleClose = () => {
  emit('close')
}

const goToMatches = () => {
  emit('close')
  router.push('/matches')
}

/**
 * 為每個慶祝粒子生成隨機樣式
 */
const particleStyle = (i) => {
  const hue = 330 + ((i * 11) % 70) // 粉紅到橘色之間
  const left = Math.random() * 100
  const delay = Math.random() * 0.6
  const duration = 1.5 + Math.random() * 1
  const size = 6 + Math.random() * 6
  return {
    '--hue': hue,
    '--left': `${left}%`,
    '--delay': `${delay}s`,
    '--duration': `${duration}s`,
    '--size': `${size}px`
  }
}
</script>

<style scoped>
/* 慶祝粒子 */
.confetti {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
}

.particle {
  position: absolute;
  top: -12px;
  left: var(--left);
  width: var(--size);
  height: var(--size);
  border-radius: 2px;
  background: hsl(var(--hue), 90%, 68%);
  opacity: 0;
  animation: confetti-fall var(--duration) var(--delay) ease-out forwards;
}

@keyframes confetti-fall {
  0% {
    opacity: 1;
    transform: translateY(0) rotate(0deg);
  }
  100% {
    opacity: 0;
    transform: translateY(100vh) rotate(720deg);
  }
}

.celebration {
  padding: var(--space-10) var(--space-6) var(--space-6);
  background: linear-gradient(150deg, #c2410c 0%, #e11d48 55%, #be185d 100%);
  color: #fff;
  text-align: center;
}

.user-avatar {
  position: relative;
  width: 112px;
  height: 112px;
  margin: 0 auto var(--space-5);
  animation: avatar-pop 0.45s 0.1s var(--easing-out) both;
}

.user-avatar img,
.avatar-placeholder {
  width: 100%;
  height: 100%;
  border: 4px solid #fff;
  border-radius: var(--radius-full);
  object-fit: cover;
}

.avatar-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-primary-100);
  color: var(--color-primary-700);
  font-size: var(--font-size-5xl);
  font-weight: var(--font-weight-bold);
}

.heart-badge {
  position: absolute;
  right: -2px;
  bottom: -2px;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: var(--radius-full);
  background: #fff;
  color: var(--color-like);
  animation: heart-beat 1.2s 0.6s ease-in-out 2;
}

@keyframes avatar-pop {
  0% {
    transform: scale(0.6);
    opacity: 0;
  }
  70% {
    transform: scale(1.06);
  }
  100% {
    transform: scale(1);
    opacity: 1;
  }
}

@keyframes heart-beat {
  0%,
  40%,
  100% {
    transform: scale(1);
  }
  20% {
    transform: scale(1.18);
  }
}

.title {
  font-size: var(--font-size-3xl);
  font-weight: var(--font-weight-extrabold);
}

.subtitle {
  margin-top: var(--space-1);
  font-size: var(--font-size-lg);
}

.details {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-6);
}

.common-interests {
  margin-bottom: var(--space-3);
  text-align: center;
  color: var(--color-text-secondary);
}

.common-interests :deep(.interest-tags) {
  justify-content: center;
  margin-top: var(--space-3);
}

@media (prefers-reduced-motion: reduce) {
  .particle {
    display: none;
  }
}
</style>
