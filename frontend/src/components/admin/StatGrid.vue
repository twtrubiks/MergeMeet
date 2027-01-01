<!--
  StatGrid.vue
  管理後台的統計數字列

  items: { label, value, icon, tone? }[]
  tone（'warning' | 'danger'）只在數字大於 0 時上色，沒有待辦時維持中性。
-->
<template>
  <dl class="stat-grid">
    <div v-for="item in items" :key="item.label" class="stat" :class="item.value > 0 && item.tone">
      <span class="stat-icon" aria-hidden="true">
        <Icon :name="item.icon" size="md" decorative />
      </span>
      <div class="stat-text">
        <dt>{{ item.label }}</dt>
        <dd>{{ item.value }}</dd>
      </div>
    </div>
  </dl>
</template>

<script setup>
import Icon from '@/components/ui/Icon.vue'

defineProps({
  items: {
    type: Array,
    required: true
  }
})
</script>

<style scoped>
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: var(--space-4);
}

.stat {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-4);
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
}

.stat-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
  color: var(--color-text-muted);
}

.stat.warning .stat-icon {
  background: var(--color-warning-soft);
  color: var(--color-warning);
}

.stat.danger .stat-icon {
  background: var(--color-danger-soft);
  color: var(--color-danger);
}

.stat-text {
  display: flex;
  flex-direction: column-reverse;
}

.stat dt {
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
}

.stat dd {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  line-height: var(--line-height-tight);
  font-variant-numeric: tabular-nums;
}
</style>
