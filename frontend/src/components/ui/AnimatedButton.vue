<template>
  <button
    :type="type"
    :disabled="disabled || loading"
    :class="['animated-btn', variant, size, { block, 'is-loading': loading }]"
    :aria-busy="loading"
    :aria-label="loading ? loadingText : undefined"
    @click="$emit('click', $event)"
  >
    <span v-if="loading" class="loader-wrapper" role="status" aria-live="polite">
      <span class="loader" aria-hidden="true"></span>
      <span class="sr-only">{{ loadingText }}</span>
    </span>
    <span v-else class="btn-content">
      <slot></slot>
    </span>
  </button>
</template>

<script setup>
defineProps({
  type: {
    type: String,
    default: 'button'
  },
  /**
   * - primary：頁面的主要操作，一個畫面只放一個
   * - like：喜歡、配對成功
   * - secondary：次要操作與取消
   * - danger：破壞性操作的最後確認
   * - danger-outline：破壞性操作的入口（點下去還有確認步驟）
   */
  variant: {
    type: String,
    default: 'primary',
    validator: (value) =>
      ['primary', 'like', 'secondary', 'danger', 'danger-outline'].includes(value)
  },
  size: {
    type: String,
    default: 'md',
    validator: (value) => ['sm', 'md'].includes(value)
  },
  /** 撐滿容器寬度 */
  block: {
    type: Boolean,
    default: false
  },
  disabled: {
    type: Boolean,
    default: false
  },
  loading: {
    type: Boolean,
    default: false
  },
  loadingText: {
    type: String,
    default: '處理中，請稍候'
  }
})

defineEmits(['click'])
</script>

<style scoped>
.animated-btn {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 48px;
  padding: var(--space-3) var(--space-6);
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  line-height: 1.25;
  white-space: nowrap;
  cursor: pointer;
  overflow: hidden;
  isolation: isolate;
  transition:
    background-color var(--duration-normal),
    border-color var(--duration-normal),
    box-shadow var(--duration-normal),
    transform var(--duration-normal) var(--easing-default);
}

.animated-btn.sm {
  min-height: var(--touch-target-min);
  padding: var(--space-2) var(--space-4);
  font-size: var(--font-size-sm);
}

.animated-btn.block {
  display: flex;
  width: 100%;
}

.animated-btn:active:not(:disabled) {
  transform: scale(0.98);
}

.btn-content {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

/* 主要操作與喜歡：實色底，hover 時有一道光澤掃過 */
.animated-btn.primary,
.animated-btn.like {
  color: #fff;
}

.animated-btn.primary {
  background: var(--color-primary-gradient);
}

.animated-btn.like {
  background: var(--color-like-strong);
}

.animated-btn.primary:hover:not(:disabled) {
  box-shadow: 0 6px 16px var(--color-primary-alpha-30);
}

.animated-btn.like:hover:not(:disabled) {
  box-shadow: 0 6px 16px var(--color-like-alpha-30);
}

.animated-btn.primary::before,
.animated-btn.like::before {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(100deg, transparent, rgba(255, 255, 255, 0.22), transparent);
  transform: translateX(-100%);
  transition: transform 0.6s;
}

.animated-btn.primary:hover:not(:disabled)::before,
.animated-btn.like:hover:not(:disabled)::before {
  transform: translateX(100%);
}

.animated-btn.secondary {
  background: var(--color-surface);
  border-color: var(--color-border);
  color: var(--color-text-primary);
}

.animated-btn.secondary:hover:not(:disabled) {
  border-color: var(--color-primary-300);
  background: var(--color-primary-50);
}

.animated-btn.danger {
  background: var(--color-danger);
  color: #fff;
}

.animated-btn.danger:hover:not(:disabled) {
  background: var(--color-danger-strong);
}

.animated-btn.danger-outline {
  background: var(--color-surface);
  border-color: var(--color-danger-border);
  color: var(--color-danger);
}

.animated-btn.danger-outline:hover:not(:disabled) {
  background: var(--color-danger-soft);
  border-color: var(--color-danger);
}

.animated-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.animated-btn.is-loading {
  cursor: wait;
}

.loader-wrapper {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.loader {
  width: 20px;
  height: 20px;
  border: 3px solid currentColor;
  border-top-color: transparent;
  border-radius: var(--radius-full);
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
