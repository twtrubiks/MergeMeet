<!--
  PageHeader.vue
  頁面標題列 - 所有登入後的頁面共用

  使用方式:
  <PageHeader title="我的配對" :count="3" />
  <PageHeader title="封鎖名單" back-to="/settings" back-label="返回設定" />
  <PageHeader title="通知"><template #actions>...</template></PageHeader>
-->
<template>
  <header class="page-header">
    <router-link v-if="backTo" :to="backTo" class="back-link">
      <Icon name="back" size="sm" decorative />
      {{ backLabel }}
    </router-link>

    <div class="title-row">
      <h1 class="page-title">
        {{ title }}
        <span v-if="count !== null" class="title-count">{{ count }}</span>
      </h1>
      <div v-if="$slots.actions" class="title-actions">
        <slot name="actions"></slot>
      </div>
    </div>

    <p v-if="subtitle" class="page-subtitle">{{ subtitle }}</p>
  </header>
</template>

<script setup>
import Icon from './Icon.vue'

defineProps({
  title: {
    type: String,
    required: true
  },
  subtitle: {
    type: String,
    default: ''
  },
  /** 標題旁的數量，null 表示不顯示 */
  count: {
    type: Number,
    default: null
  },
  /** 次級頁面的返回路徑；導覽列直接到得了的頁面不需要 */
  backTo: {
    type: String,
    default: ''
  },
  backLabel: {
    type: String,
    default: '返回'
  }
})
</script>

<style scoped>
.page-header {
  margin-bottom: var(--space-5);
}

.back-link {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  min-height: var(--touch-target-min);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  text-decoration: none;
}

.back-link:hover {
  color: var(--color-primary-700);
}

.title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  min-height: var(--touch-target-min);
}

.page-title {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  font-size: 1.75rem;
  font-weight: var(--font-weight-extrabold);
  line-height: var(--line-height-tight);
  color: var(--color-text-primary);
}

.title-count {
  padding: 2px 10px;
  border-radius: var(--radius-full);
  background: var(--color-primary-alpha-10);
  color: var(--color-primary-700);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-bold);
}

.title-actions {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  flex-shrink: 0;
}

.page-subtitle {
  margin-top: var(--space-1);
  color: var(--color-text-muted);
}

@media (max-width: 480px) {
  .page-title {
    font-size: var(--font-size-2xl);
  }
}
</style>
