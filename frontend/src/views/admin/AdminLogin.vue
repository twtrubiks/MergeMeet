<template>
  <AuthLayout title="管理後台" subtitle="請使用管理員帳號登入">
    <form @submit.prevent="handleLogin">
      <FloatingInput
        id="admin-email"
        v-model="formData.email"
        label="Email"
        type="email"
        autocomplete="email"
        :disabled="loading"
        :required="true"
      />
      <FloatingInput
        id="admin-password"
        v-model="formData.password"
        label="密碼"
        type="password"
        autocomplete="current-password"
        :disabled="loading"
        :required="true"
        :error="error"
        :show-password-toggle="true"
      />

      <AnimatedButton
        type="submit"
        block
        :disabled="!formData.email || !formData.password"
        :loading="loading"
      >
        登入管理後台
      </AnimatedButton>
    </form>
  </AuthLayout>
</template>

<script setup>
import { apiErrorMessage } from '@/utils/apiError'
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import apiClient from '@/api/client'
import { useUserStore } from '@/stores/user'
import AuthLayout from '@/components/layout/AuthLayout.vue'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import FloatingInput from '@/components/ui/FloatingInput.vue'
import { logger } from '@/utils/logger'

const router = useRouter()
const userStore = useUserStore()

const loading = ref(false)
const error = ref('')
const formData = ref({
  email: '',
  password: ''
})

const handleLogin = async () => {
  error.value = ''
  loading.value = true

  try {
    // 調用管理員登入 API
    const response = await apiClient.post('/auth/admin-login', {
      email: formData.value.email,
      password: formData.value.password
    })

    // 儲存 token（refresh token 僅存於 HttpOnly Cookie）
    userStore.saveTokens({
      access_token: response.data.access_token
    })

    // 初始化用戶狀態（is_admin 會從 token 解析）
    userStore.initializeFromToken()

    router.push('/admin')
  } catch (err) {
    logger.error('管理員登入失敗:', err)
    error.value = apiErrorMessage(err, '登入失敗，請稍後再試')
  } finally {
    loading.value = false
  }
}
</script>
