<template>
  <div class="interest-selector">
    <h2 class="section-title">興趣標籤</h2>
    <p class="hint" role="status">
      選擇 3–10 個興趣標籤，已選擇 {{ selectedCount }} 個
      <span v-if="selectedCount < 3" class="hint-warning">至少再選 {{ 3 - selectedCount }} 個</span>
    </p>

    <!-- 分類標籤 -->
    <template v-if="Object.keys(tagsByCategory).length > 0">
      <section v-for="(tags, category) in tagsByCategory" :key="category" class="category">
        <h3 class="category-title">{{ getCategoryName(category) }}</h3>
        <div class="tag-list">
          <button
            v-for="tag in tags"
            :key="tag.id"
            type="button"
            class="tag-button"
            :class="{ selected: isSelected(tag.id) }"
            :aria-pressed="isSelected(tag.id)"
            :disabled="!isSelected(tag.id) && selectedCount >= 10"
            @click="toggleTag(tag.id)"
          >
            <span v-if="tag.icon" aria-hidden="true">{{ tag.icon }}</span>
            {{ tag.name }}
          </button>
        </div>
      </section>
    </template>

    <!-- 載入中 -->
    <HeartLoader v-else-if="profileStore.loading" text="載入標籤中..." />

    <!-- 無資料 -->
    <p v-else class="hint">目前沒有可用的興趣標籤</p>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useProfileStore } from '@/stores/profile'
import HeartLoader from '@/components/ui/HeartLoader.vue'

const props = defineProps({
  modelValue: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['update:modelValue'])

const profileStore = useProfileStore()

// 已選擇的標籤數量
const selectedCount = computed(() => props.modelValue.length)

// 依分類分組的標籤
const tagsByCategory = computed(() => profileStore.getTagsByCategory)

/**
 * 取得分類名稱
 */
const getCategoryName = (category) => {
  const names = {
    sports: '運動',
    music: '音樂',
    food: '美食',
    travel: '旅遊',
    art: '藝術',
    reading: '閱讀',
    tech: '科技',
    pets: '寵物',
    entertainment: '影視娛樂',
    others: '其他'
  }
  return names[category] || category
}

/**
 * 檢查是否已選擇
 */
const isSelected = (tagId) => {
  return props.modelValue.includes(tagId)
}

/**
 * 切換標籤選擇狀態
 */
const toggleTag = (tagId) => {
  const selected = [...props.modelValue]

  if (isSelected(tagId)) {
    // 取消選擇
    const index = selected.indexOf(tagId)
    selected.splice(index, 1)
  } else {
    // 選擇（最多 10 個）
    if (selected.length < 10) {
      selected.push(tagId)
    }
  }

  emit('update:modelValue', selected)
}
</script>

<style scoped>
.hint {
  margin-bottom: var(--space-5);
  color: var(--color-text-muted);
}

.hint-warning {
  color: var(--color-warning);
  font-weight: var(--font-weight-semibold);
}

.category + .category {
  margin-top: var(--space-5);
}

.category-title {
  margin-bottom: var(--space-3);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-secondary);
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.tag-button {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  min-height: var(--touch-target-min);
  padding: 0 var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-full);
  background: var(--color-surface);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  cursor: pointer;
  transition:
    background-color var(--duration-normal),
    border-color var(--duration-normal);
}

.tag-button:hover:not(:disabled) {
  border-color: var(--color-primary-400);
}

.tag-button.selected {
  border-color: var(--color-primary-600);
  background: var(--color-primary-600);
  color: #fff;
}

.tag-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
