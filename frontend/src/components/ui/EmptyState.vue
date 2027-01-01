<!--
  EmptyState.vue
  空狀態 - 圖示、標題、說明與下一步操作

  使用方式:
  <EmptyState icon="heart-outline" title="還沒有配對" message="開始探索吧">
    <AnimatedButton>開始探索</AnimatedButton>
  </EmptyState>
-->
<template>
  <div class="empty-state">
    <div class="empty-icon" aria-hidden="true">
      <Icon :name="icon" size="lg" decorative />
    </div>
    <h2 class="empty-title">{{ title }}</h2>
    <p v-if="message" class="empty-message">{{ message }}</p>
    <div v-if="$slots.default" class="empty-actions">
      <slot></slot>
    </div>
  </div>
</template>

<script setup>
import Icon from './Icon.vue'

defineProps({
  icon: {
    type: String,
    required: true
  },
  title: {
    type: String,
    required: true
  },
  message: {
    type: String,
    default: ''
  }
})
</script>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: var(--space-12) var(--space-5);
}

.empty-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 80px;
  height: 80px;
  margin-bottom: var(--space-5);
  border-radius: var(--radius-full);
  background: var(--color-primary-100);
  color: var(--color-primary-600);
}

.empty-title {
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-bold);
  margin-bottom: var(--space-2);
}

.empty-message {
  max-width: 36ch;
  color: var(--color-text-muted);
}

.empty-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: var(--space-3);
  margin-top: var(--space-6);
}
</style>
