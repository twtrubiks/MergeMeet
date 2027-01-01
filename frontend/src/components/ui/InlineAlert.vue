<!--
  InlineAlert.vue
  頁內提示 - 表單錯誤、儲存成功、注意事項

  使用方式:
  <InlineAlert v-if="error" tone="error">{{ error }}</InlineAlert>
-->
<template>
  <div class="inline-alert" :class="tone" :role="tone === 'error' ? 'alert' : 'status'">
    <Icon :name="ICONS[tone]" size="sm" decorative class="alert-icon" />
    <div class="alert-body"><slot></slot></div>
  </div>
</template>

<script setup>
import Icon from './Icon.vue'

const ICONS = {
  error: 'alert-outline',
  warning: 'warning',
  success: 'check-circle',
  info: 'info'
}

defineProps({
  tone: {
    type: String,
    default: 'info',
    validator: (value) => ['error', 'warning', 'success', 'info'].includes(value)
  }
})
</script>

<style scoped>
.inline-alert {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-4);
  border: 1px solid;
  border-radius: var(--radius-md);
  font-size: var(--font-size-sm);
  line-height: var(--line-height-normal);
  text-align: left;
}

.alert-icon {
  flex-shrink: 0;
  margin-top: 1px;
}

.alert-body {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}

.inline-alert.error {
  background: var(--color-danger-soft);
  border-color: var(--color-danger-border);
  color: var(--color-danger);
}

.inline-alert.warning {
  background: var(--color-warning-soft);
  border-color: var(--color-warning-border);
  color: var(--color-warning);
}

.inline-alert.success {
  background: var(--color-success-soft);
  border-color: var(--color-success-border);
  color: var(--color-success);
}

.inline-alert.info {
  background: var(--color-surface-muted);
  border-color: var(--color-border-light);
  color: var(--color-text-secondary);
}
</style>
