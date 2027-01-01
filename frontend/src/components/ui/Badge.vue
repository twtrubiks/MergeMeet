<template>
  <span class="badge" :class="[variant, size]">
    <slot></slot>
  </span>
</template>

<script setup>
defineProps({
  variant: {
    type: String,
    default: 'default', // default, primary, success, warning, danger, info
    validator: (value) =>
      ['default', 'primary', 'success', 'warning', 'danger', 'info'].includes(value)
  },
  size: {
    type: String,
    default: 'medium', // small, medium, large
    validator: (value) => ['small', 'medium', 'large'].includes(value)
  }
})
</script>

<style scoped>
.badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-1);
  border: 1px solid transparent;
  border-radius: var(--radius-full);
  font-weight: var(--font-weight-semibold);
  line-height: 1.4;
  white-space: nowrap;
}

.badge.small {
  padding: 2px 8px;
  font-size: var(--font-size-xs);
}

.badge.medium {
  padding: 3px 10px;
  font-size: 0.8125rem;
}

.badge.large {
  padding: 6px 14px;
  font-size: var(--font-size-sm);
}

.badge.default,
.badge.info {
  background: var(--color-surface-muted);
  border-color: var(--color-border);
  color: var(--color-text-secondary);
}

.badge.primary {
  background: var(--color-primary-100);
  border-color: var(--color-primary-200);
  color: var(--color-primary-800);
}

.badge.success {
  background: var(--color-success-soft);
  border-color: var(--color-success-border);
  color: var(--color-success);
}

.badge.warning {
  background: var(--color-warning-soft);
  border-color: var(--color-warning-border);
  color: var(--color-warning);
}

.badge.danger {
  background: var(--color-danger-soft);
  border-color: var(--color-danger-border);
  color: var(--color-danger);
}
</style>
