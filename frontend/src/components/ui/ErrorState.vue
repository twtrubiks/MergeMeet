<!--
  ErrorState.vue
  錯誤狀態元件 - 提供可操作的錯誤顯示

  使用方式:
  <ErrorState
    title="無法載入資料"
    message="請檢查網路連線後重試"
    @retry="handleRetry"
  />

  <ErrorState
    variant="warning"
    title="找不到資料"
    :show-retry="false"
  />
-->
<template>
  <div class="error-state" :class="variant" role="alert" aria-live="polite">
    <!-- 圖標 -->
    <div class="error-icon" aria-hidden="true">
      <n-icon :size="iconSize">
        <component :is="iconComponent" />
      </n-icon>
    </div>

    <!-- 標題 -->
    <h3 class="error-title">{{ title }}</h3>

    <!-- 描述訊息 -->
    <p v-if="message" class="error-message">{{ message }}</p>

    <!-- 操作按鈕 -->
    <div v-if="showRetry" class="error-actions">
      <AnimatedButton @click="$emit('retry')">
        <Icon name="refresh" size="sm" decorative />
        {{ retryText }}
      </AnimatedButton>
    </div>

    <!-- 自訂操作插槽 -->
    <div v-if="$slots.actions" class="error-actions">
      <slot name="actions"></slot>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { NIcon } from 'naive-ui'
// 保留 NIcon 和圖標導入用於動態 iconComponent（依據 variant 切換圖標）
import { AlertCircleOutline, WarningOutline, InformationCircleOutline } from '@vicons/ionicons5'
import AnimatedButton from './AnimatedButton.vue'
import Icon from './Icon.vue'

const props = defineProps({
  /**
   * 錯誤標題
   */
  title: {
    type: String,
    default: '發生錯誤'
  },
  /**
   * 錯誤描述訊息
   */
  message: {
    type: String,
    default: ''
  },
  /**
   * 變體類型
   * @type {'error' | 'warning' | 'info'}
   */
  variant: {
    type: String,
    default: 'error',
    validator: (value) => ['error', 'warning', 'info'].includes(value)
  },
  /**
   * 是否顯示重試按鈕
   */
  showRetry: {
    type: Boolean,
    default: true
  },
  /**
   * 重試按鈕文字
   */
  retryText: {
    type: String,
    default: '重試'
  },
  /**
   * 圖標大小
   */
  iconSize: {
    type: Number,
    default: 56
  }
})

defineEmits(['retry'])

// 根據變體選擇圖標
const iconComponent = computed(() => {
  const icons = {
    error: AlertCircleOutline,
    warning: WarningOutline,
    info: InformationCircleOutline
  }
  return icons[props.variant]
})
</script>

<style scoped>
.error-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: var(--space-12) var(--space-5);
}

.error-icon {
  margin-bottom: var(--space-4);
  line-height: 1;
}

.error-state.error .error-icon {
  color: var(--color-danger);
}

.error-state.warning .error-icon {
  color: var(--color-warning-dot);
}

.error-state.info .error-icon {
  color: var(--color-primary-600);
}

.error-title {
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-bold);
  margin-bottom: var(--space-2);
}

.error-message {
  max-width: 40ch;
  color: var(--color-text-muted);
}

.error-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: var(--space-3);
  margin-top: var(--space-6);
}
</style>
