<template>
  <!-- 成功狀態 -->
  <AuthLayout v-if="emailSent" title="郵件已發送">
    <InlineAlert tone="success">
      我們已發送密碼重置郵件到 <strong>{{ formData.email }}</strong>
    </InlineAlert>
    <p class="sent-hint">
      請查看您的收件匣（包括垃圾郵件）。重置連結將在 <strong>30 分鐘</strong>後失效。
    </p>
    <AnimatedButton block @click="goToLogin">返回登入</AnimatedButton>
  </AuthLayout>

  <!-- 表單 -->
  <AuthLayout v-else title="忘記密碼" subtitle="輸入您的 Email，我們將發送重置連結">
    <form @submit.prevent="handleSubmit">
      <FloatingInput
        id="email"
        v-model="formData.email"
        label="Email"
        type="email"
        autocomplete="email"
        :disabled="isLoading"
        :required="true"
        :error="error"
      />

      <!-- 速率限制提示 -->
      <InlineAlert v-if="rateLimitMessage" tone="warning" class="form-alert">
        {{ rateLimitMessage }}
      </InlineAlert>

      <AnimatedButton
        type="submit"
        block
        :disabled="!isFormValid || isLoading"
        :loading="isLoading"
      >
        發送重置郵件
      </AnimatedButton>
    </form>

    <template #footer>
      記起密碼了？<router-link to="/login" class="text-link">返回登入</router-link>
    </template>
  </AuthLayout>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import apiClient from '@/api/client'
import AuthLayout from '@/components/layout/AuthLayout.vue'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import FloatingInput from '@/components/ui/FloatingInput.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'

const router = useRouter()

// 表單資料
const formData = ref({
  email: ''
})

// 狀態管理
const isLoading = ref(false)
const error = ref('')
const emailSent = ref(false)
const rateLimitMessage = ref('')

// 計算屬性
const isFormValid = computed(() => {
  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
  return formData.value.email && emailRegex.test(formData.value.email)
})

// 方法
const handleSubmit = async () => {
  error.value = ''
  rateLimitMessage.value = ''
  isLoading.value = true

  try {
    // API 呼叫 - 無尾隨斜線
    await apiClient.post('/auth/forgot-password', {
      email: formData.value.email
    })

    // 顯示成功狀態
    emailSent.value = true
  } catch (err) {
    if (err.response?.status === 429) {
      // 速率限制
      rateLimitMessage.value = err.response.data.detail
    } else {
      error.value = '發送失敗，請稍後再試'
    }
    console.error('忘記密碼錯誤:', err)
  } finally {
    isLoading.value = false
  }
}

const goToLogin = () => {
  router.push('/login')
}
</script>

<style scoped>
.form-alert {
  margin-bottom: var(--space-5);
}

.sent-hint {
  margin: var(--space-5) 0 var(--space-6);
  color: var(--color-text-secondary);
}
</style>
