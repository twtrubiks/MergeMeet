<!--
  NotificationIcon.vue
  通知類型的圓形圖示 - 導覽列鈴鐺與通知中心共用
-->
<template>
  <span class="notification-icon" :class="display.tone" aria-hidden="true">
    <Icon :name="display.icon" size="sm" decorative />
  </span>
</template>

<script setup>
import { computed } from 'vue'
import { notificationDisplay } from '@/utils/notificationDisplay'
import Icon from './Icon.vue'

const props = defineProps({
  type: {
    type: String,
    default: ''
  }
})

const display = computed(() => notificationDisplay(props.type))
</script>

<style scoped>
.notification-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  border-radius: var(--radius-full);
  background: var(--color-primary-100);
  color: var(--color-primary-700);
}

.notification-icon.match,
.notification-icon.liked {
  background: var(--color-like-soft);
  color: var(--color-like);
}
</style>
