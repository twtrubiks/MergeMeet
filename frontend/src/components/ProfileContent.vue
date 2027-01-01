<!--
  ProfileContent.vue
  完整個人檔案內容 - 探索頁與用戶詳情彈窗共用同一份版面

  閱讀順序刻意安排成「先認識這個人」：
  第一張照片 → 你們都喜歡 → 關於我 → 其餘照片 → 其他興趣
-->
<template>
  <div class="profile-content">
    <div class="photo hero-photo">
      <img
        v-if="photos.length > 0"
        :src="photos[0]"
        :alt="`${user.display_name} 的照片`"
        @error="showFallbackPhoto"
      />
      <div v-else class="photo-placeholder" aria-hidden="true">
        {{ user.display_name?.[0] || '?' }}
      </div>
    </div>

    <div class="sections">
      <div class="identity">
        <div>
          <h2 class="name">
            {{ user.display_name }} <span class="age">{{ user.age }}</span>
          </h2>
          <p v-if="metaText" class="meta">
            <Icon name="location" size="xs" decorative />
            {{ metaText }}
          </p>
        </div>
        <slot name="identity-actions"></slot>
      </div>

      <section v-if="commonTags.length > 0" class="common">
        <h3 class="heading">你們都喜歡</h3>
        <InterestTags :tags="commonTags" />
      </section>

      <section v-if="user.bio">
        <h3 class="heading">關於我</h3>
        <p class="bio">{{ user.bio }}</p>
      </section>

      <div v-for="(photo, index) in photos.slice(1)" :key="photo" class="photo">
        <img
          :src="photo"
          :alt="`${user.display_name} 的照片 ${index + 2}`"
          loading="lazy"
          @error="showFallbackPhoto"
        />
      </div>

      <section v-if="otherTags.length > 0">
        <h3 class="heading">{{ commonTags.length > 0 ? '其他興趣' : '興趣' }}</h3>
        <InterestTags :tags="otherTags" />
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import Icon from '@/components/ui/Icon.vue'
import InterestTags from '@/components/ui/InterestTags.vue'
import { formatDistance } from '@/utils/distance'

const props = defineProps({
  user: {
    type: Object,
    required: true
  }
})

const photos = computed(() => (Array.isArray(props.user.photos) ? props.user.photos : []))

// 共同興趣（配對理由），依候選人興趣順序
const commonTags = computed(() =>
  (props.user.common_interests || []).map((name) => ({ name, common: true }))
)

// 其餘興趣（排除已列在共同興趣的，避免重複顯示）
const otherTags = computed(() => {
  const common = new Set(props.user.common_interests || [])
  return (props.user.interests || [])
    .filter((name) => !common.has(name))
    .map((name) => ({ name, common: false }))
})

const metaText = computed(() => {
  const parts = []
  if (props.user.distance_km != null) parts.push(formatDistance(props.user.distance_km))
  if (props.user.location_name) parts.push(props.user.location_name)
  return parts.join('・')
})

/** 照片載入失敗時換成預設頭像 */
const showFallbackPhoto = (event) => {
  if (!event.target.src.endsWith('/default-avatar.svg')) {
    event.target.src = '/default-avatar.svg'
  }
}
</script>

<style scoped>
.photo {
  overflow: hidden;
  background: var(--color-primary-100);
}

.photo img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

/* 首圖限制高度：第一個畫面就要看得到名字和共同興趣，不是只有照片 */
.hero-photo {
  height: clamp(240px, 44dvh, 420px);
}

/* 人像的臉多半在上半部，橫向裁切時焦點往上移才不會切到頭 */
.hero-photo img {
  object-position: center 25%;
}

.sections .photo {
  aspect-ratio: 4 / 3;
  border-radius: var(--radius-md);
}

.photo-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--color-primary-600);
  font-size: 96px;
  font-weight: var(--font-weight-bold);
}

.sections {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
  padding: var(--space-5) var(--space-6) var(--space-6);
}

.identity {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
}

.name {
  font-size: 1.75rem;
  font-weight: var(--font-weight-extrabold);
  line-height: var(--line-height-tight);
  overflow-wrap: anywhere;
}

.age {
  font-weight: var(--font-weight-normal);
  color: var(--color-text-muted);
}

.meta {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  margin-top: var(--space-1);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.heading {
  margin-bottom: var(--space-3);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-bold);
}

.common {
  padding: var(--space-4);
  border-radius: var(--radius-md);
  background: var(--color-primary-50);
}

.bio {
  font-size: var(--font-size-lg);
  line-height: var(--line-height-relaxed);
  color: var(--color-text-secondary);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

@media (max-width: 480px) {
  .sections {
    padding: var(--space-4) var(--space-4) var(--space-5);
  }

  .name {
    font-size: var(--font-size-2xl);
  }
}
</style>
