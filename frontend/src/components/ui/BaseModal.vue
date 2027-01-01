<!--
  BaseModal.vue
  彈窗外殼 - 遮罩、容器、標題列、ESC 與點擊遮罩關閉、背景鎖定捲動

  使用方式:
  <BaseModal :show="show" title="舉報用戶" @close="close">
    內容
    <template #footer>按鈕</template>
  </BaseModal>

  沒有 title 時以 label 提供螢幕閱讀器名稱，關閉鈕改為浮在內容上方。
-->
<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="show" class="modal-overlay" @click.self="$emit('close')">
        <slot name="backdrop"></slot>
        <div
          ref="panelRef"
          class="modal-panel"
          :style="{ maxWidth: `${width}px` }"
          role="dialog"
          aria-modal="true"
          :aria-label="title || label"
          tabindex="-1"
        >
          <div v-if="title" class="modal-header">
            <h2 class="modal-title">{{ title }}</h2>
            <button v-if="closable" class="icon-btn" aria-label="關閉" @click="$emit('close')">
              <Icon name="close-outline" size="md" decorative />
            </button>
          </div>
          <button
            v-else-if="closable"
            class="floating-close"
            aria-label="關閉"
            @click="$emit('close')"
          >
            <Icon name="close-outline" size="md" decorative />
          </button>

          <div class="modal-body" :class="{ flush }">
            <slot></slot>
          </div>

          <div v-if="$slots.footer" class="modal-footer">
            <slot name="footer"></slot>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { nextTick, onUnmounted, ref, watch } from 'vue'
import Icon from './Icon.vue'

const props = defineProps({
  show: {
    type: Boolean,
    required: true
  },
  title: {
    type: String,
    default: ''
  },
  label: {
    type: String,
    default: ''
  },
  width: {
    type: Number,
    default: 480
  },
  closable: {
    type: Boolean,
    default: true
  },
  /** 內容貼齊邊緣（例如頂端是滿版照片） */
  flush: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['close'])

const panelRef = ref(null)
let lastFocused = null

const handleKeydown = (event) => {
  if (event.key === 'Escape') {
    emit('close')
  }
}

const activate = () => {
  lastFocused = document.activeElement
  window.addEventListener('keydown', handleKeydown)
  document.body.style.overflow = 'hidden'
  nextTick(() => panelRef.value?.focus())
}

const deactivate = () => {
  window.removeEventListener('keydown', handleKeydown)
  document.body.style.overflow = ''
  lastFocused?.focus?.()
  lastFocused = null
}

watch(
  () => props.show,
  (isOpen, wasOpen) => {
    if (isOpen) activate()
    else if (wasOpen) deactivate()
  },
  { immediate: true }
)

onUnmounted(() => {
  if (props.show) deactivate()
})
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-modal);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
  background: rgba(45, 34, 38, 0.55);
  overflow: hidden;
}

.modal-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  width: 100%;
  max-height: calc(100dvh - var(--space-8));
  background: var(--color-surface);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-modal);
  overflow: hidden;
}

.modal-panel:focus {
  outline: none;
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-4) var(--space-4) 0 var(--space-6);
}

.modal-title {
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-bold);
}

.floating-close {
  position: absolute;
  top: var(--space-3);
  right: var(--space-3);
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  width: var(--touch-target-min);
  height: var(--touch-target-min);
  border: none;
  border-radius: var(--radius-full);
  background: rgba(255, 255, 255, 0.92);
  color: var(--color-text-primary);
  box-shadow: var(--shadow-sm);
  cursor: pointer;
}

.floating-close:hover {
  background: var(--color-surface);
}

.modal-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: var(--space-4) var(--space-6) var(--space-6);
}

.modal-body.flush {
  padding: 0;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-3);
  padding: var(--space-4) var(--space-6);
  border-top: 1px solid var(--color-border-light);
}

.modal-enter-active,
.modal-leave-active {
  transition: opacity var(--duration-slow) var(--easing-default);
}

.modal-enter-active .modal-panel,
.modal-leave-active .modal-panel {
  transition: transform var(--duration-slow) var(--easing-out);
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-from .modal-panel,
.modal-leave-to .modal-panel {
  transform: translateY(16px);
}

@media (max-width: 480px) {
  .modal-footer > :deep(*) {
    flex: 1;
  }
}
</style>
