<!--
  PersonCard.vue
  人物卡片 - 配對列表與誰喜歡我共用

  使用方式:
  <PersonCard :person="user" @open="showDetail(user)">
    <template #meta>12月28日配對</template>
    <template #actions>按鈕</template>
  </PersonCard>
-->
<template>
  <article class="person-card">
    <button
      class="person-main"
      :aria-label="`查看 ${person.display_name} 的完整資料`"
      @click="$emit('open')"
    >
      <span class="avatar">
        <img v-if="person.photos?.length" :src="person.photos[0]" alt="" />
        <span v-else class="avatar-placeholder">{{ (person.display_name || 'U')[0] }}</span>
        <span v-if="online" class="online-dot"></span>
      </span>

      <span class="person-info">
        <span class="name-row">
          <span class="name">{{ person.display_name }}</span>
          <span class="age">{{ person.age }}</span>
          <span v-if="isNew" class="new-tag">新配對</span>
        </span>
        <span class="meta-row">
          <span v-if="online" class="online-text">在線</span>
          <span v-if="person.distance_km != null">{{ formatDistance(person.distance_km) }}</span>
          <slot name="meta"></slot>
        </span>
      </span>
    </button>

    <InterestTags :tags="displayInterests(person, MAX_INTERESTS)" :more="hiddenCount" small />

    <div class="person-actions">
      <slot name="actions"></slot>
    </div>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import InterestTags from '@/components/ui/InterestTags.vue'
import { formatDistance } from '@/utils/distance'
import { displayInterests } from '@/utils/interests'

// 卡片最多顯示的興趣數
const MAX_INTERESTS = 3

const props = defineProps({
  person: {
    type: Object,
    required: true
  },
  isNew: {
    type: Boolean,
    default: false
  }
})

defineEmits(['open'])

const hiddenCount = computed(() => (props.person.interests?.length || 0) - MAX_INTERESTS)

/** 最近 5 分鐘內活躍視為在線 */
const online = computed(() => {
  const lastActive = props.person.last_active
  if (!lastActive) return false
  return (Date.now() - new Date(lastActive)) / (1000 * 60) < 5
})
</script>

<style scoped>
.person-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  transition: box-shadow var(--duration-slow) var(--easing-default);
}

.person-card:hover {
  box-shadow: var(--shadow-card-hover);
}

.person-main {
  display: flex;
  align-items: center;
  gap: var(--space-4);
  border: none;
  border-radius: var(--radius-md);
  background: none;
  text-align: left;
  cursor: pointer;
}

.avatar {
  position: relative;
  flex-shrink: 0;
  width: 72px;
  height: 72px;
}

.avatar img,
.avatar-placeholder {
  width: 100%;
  height: 100%;
  border-radius: var(--radius-full);
  object-fit: cover;
}

.avatar-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-primary-gradient);
  color: #fff;
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
}

.online-dot {
  position: absolute;
  right: 2px;
  bottom: 2px;
  width: 16px;
  height: 16px;
  border: 3px solid var(--color-surface);
  border-radius: var(--radius-full);
  background: var(--color-success-dot);
}

.person-info {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  min-width: 0;
}

.name-row {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.name {
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-bold);
  overflow-wrap: anywhere;
}

.age {
  font-size: var(--font-size-lg);
  color: var(--color-text-muted);
}

.new-tag {
  align-self: center;
  padding: 2px 8px;
  border-radius: var(--radius-full);
  background: var(--color-like-soft);
  color: var(--color-like-strong);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-bold);
}

.meta-row {
  display: flex;
  flex-wrap: wrap;
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
}

.meta-row > * + *::before {
  content: '・';
}

.online-text {
  color: var(--color-success);
  font-weight: var(--font-weight-semibold);
}

.person-actions {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  margin-top: auto;
}
</style>
