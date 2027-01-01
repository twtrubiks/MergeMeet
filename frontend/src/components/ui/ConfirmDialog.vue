<!--
  ConfirmDialog.vue
  確認彈窗 - 取消配對、解除封鎖等需要再次確認的操作

  使用方式:
  <ConfirmDialog
    :show="!!target"
    title="確定要取消配對？"
    message="此操作無法復原"
    confirm-text="取消配對"
    danger
    :loading="isSubmitting"
    @confirm="submit"
    @cancel="target = null"
  />
-->
<template>
  <BaseModal :show="show" :title="title" :width="420" :closable="false" @close="$emit('cancel')">
    <p class="confirm-message">{{ message }}</p>
    <template #footer>
      <AnimatedButton variant="secondary" :disabled="loading" @click="$emit('cancel')">
        {{ cancelText }}
      </AnimatedButton>
      <AnimatedButton
        :variant="danger ? 'danger' : 'primary'"
        :loading="loading"
        @click="$emit('confirm')"
      >
        {{ confirmText }}
      </AnimatedButton>
    </template>
  </BaseModal>
</template>

<script setup>
import AnimatedButton from './AnimatedButton.vue'
import BaseModal from './BaseModal.vue'

defineProps({
  show: {
    type: Boolean,
    required: true
  },
  title: {
    type: String,
    required: true
  },
  message: {
    type: String,
    default: ''
  },
  confirmText: {
    type: String,
    default: '確定'
  },
  cancelText: {
    type: String,
    default: '返回'
  },
  danger: {
    type: Boolean,
    default: false
  },
  loading: {
    type: Boolean,
    default: false
  }
})

defineEmits(['confirm', 'cancel'])
</script>

<style scoped>
.confirm-message {
  color: var(--color-text-secondary);
}
</style>
