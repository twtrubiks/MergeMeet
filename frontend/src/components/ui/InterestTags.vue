<!--
  InterestTags.vue
  興趣標籤列 - 共同興趣以實色加愛心標示，其餘為淺色

  使用方式:
  <InterestTags :tags="displayInterests(user, 3)" :more="2" />
  tags: Array<{ name: string, common: boolean }>
-->
<template>
  <ul v-if="tags.length > 0" class="interest-tags" :class="{ small }">
    <li v-for="tag in tags" :key="tag.name" class="tag" :class="{ common: tag.common }">
      <template v-if="tag.common">
        <Icon name="heart" size="xs" decorative />
        <span class="sr-only">共同興趣：</span>
      </template>
      {{ tag.name }}
    </li>
    <li v-if="more > 0" class="tag more">+{{ more }}</li>
  </ul>
</template>

<script setup>
import Icon from './Icon.vue'

defineProps({
  tags: {
    type: Array,
    required: true
  },
  more: {
    type: Number,
    default: 0
  },
  small: {
    type: Boolean,
    default: false
  }
})
</script>

<style scoped>
.interest-tags {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  list-style: none;
}

.tag {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  padding: 6px 14px;
  border-radius: var(--radius-full);
  background: var(--color-primary-100);
  color: var(--color-primary-800);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  line-height: 1.4;
}

/* 共同興趣：實色主色底 + 白字（對比 4.7:1，符合 WCAG AA 小字） */
.tag.common {
  background: var(--color-primary-600);
  color: #fff;
  font-weight: var(--font-weight-semibold);
}

.tag.more {
  background: var(--color-surface-muted);
  color: var(--color-text-muted);
}

.small .tag {
  padding: 3px 10px;
  font-size: 0.8125rem;
}
</style>
