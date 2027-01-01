<!--
  UserDetailModal.vue
  用戶詳情彈窗 - 配對列表、誰喜歡我與聊天室使用，內容與探索頁相同
-->
<template>
  <BaseModal :show="show" label="用戶詳情" flush @close="$emit('close')">
    <ProfileContent :user="user" />
  </BaseModal>
</template>

<script setup>
import ProfileContent from '@/components/ProfileContent.vue'
import BaseModal from '@/components/ui/BaseModal.vue'

defineProps({
  show: {
    type: Boolean,
    required: true
  },
  user: {
    type: Object,
    default: () => ({})
  }
})

defineEmits(['close'])
</script>
