<template>
  <!-- 載入中 - 驗證 Token -->
  <AuthLayout v-if="verifying" title="重置密碼">
    <HeartLoader text="驗證重置連結中..." />
  </AuthLayout>

  <!-- Token 無效 -->
  <AuthLayout v-else-if="!tokenValid" title="連結無效">
    <InlineAlert tone="error" class="form-alert">{{ tokenError }}</InlineAlert>
    <AnimatedButton block @click="goToForgotPassword">重新申請</AnimatedButton>
    <template #footer>
      <router-link to="/login" class="text-link">返回登入</router-link>
    </template>
  </AuthLayout>

  <!-- 成功狀態 -->
  <AuthLayout v-else-if="resetSuccess" title="密碼已更新">
    <InlineAlert tone="success" class="form-alert">請使用新密碼登入。</InlineAlert>
    <AnimatedButton block @click="goToLogin">前往登入</AnimatedButton>
  </AuthLayout>

  <!-- 重置表單 -->
  <AuthLayout v-else title="設定新密碼">
    <template v-if="userEmail" #subtitle>
      <p>
        正在為 <strong>{{ userEmail }}</strong> 重置密碼
      </p>
    </template>

    <form @submit.prevent="handleSubmit">
      <!-- 新密碼 -->
      <FloatingInput
        id="new-password"
        v-model="formData.newPassword"
        label="新密碼"
        type="password"
        autocomplete="new-password"
        :disabled="isLoading"
        :required="true"
      />

      <!-- 密碼規則提示 -->
      <PasswordRules v-if="formData.newPassword" :strength="passwordStrength" />

      <!-- 確認密碼 -->
      <FloatingInput
        id="confirm-password"
        v-model="formData.confirmPassword"
        label="確認新密碼"
        type="password"
        autocomplete="new-password"
        :disabled="isLoading"
        :required="true"
        :error="passwordMismatchError"
      />

      <!-- 錯誤訊息 -->
      <InlineAlert v-if="error" tone="error" class="form-alert">{{ error }}</InlineAlert>

      <AnimatedButton
        type="submit"
        block
        :disabled="!isFormValid || isLoading"
        :loading="isLoading"
      >
        重置密碼
      </AnimatedButton>
    </form>
  </AuthLayout>
</template>

<script setup>
import { apiErrorMessage } from '@/utils/apiError'
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import apiClient from '@/api/client'
import AuthLayout from '@/components/layout/AuthLayout.vue'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import FloatingInput from '@/components/ui/FloatingInput.vue'
import HeartLoader from '@/components/ui/HeartLoader.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'
import PasswordRules from '@/components/ui/PasswordRules.vue'

const route = useRoute()
const router = useRouter()

// 表單資料
const formData = ref({
  newPassword: '',
  confirmPassword: ''
})

// 狀態管理
const isLoading = ref(false)
const error = ref('')
const verifying = ref(true)
const tokenValid = ref(false)
const tokenError = ref('')
const resetSuccess = ref(false)
const userEmail = ref('')

// Token 從 URL 獲取
const token = computed(() => route.query.token)

// 計算密碼強度
const passwordStrength = computed(() => {
  const pwd = formData.value.newPassword
  if (!pwd) return { length: false, uppercase: false, lowercase: false, number: false }

  return {
    length: pwd.length >= 8,
    uppercase: /[A-Z]/.test(pwd),
    lowercase: /[a-z]/.test(pwd),
    number: /\d/.test(pwd)
  }
})

// 密碼不一致錯誤
const passwordMismatchError = computed(() => {
  if (!formData.value.confirmPassword) return ''
  if (formData.value.newPassword !== formData.value.confirmPassword) {
    return '兩次密碼輸入不一致'
  }
  return ''
})

// 表單驗證
const isFormValid = computed(() => {
  const strength = passwordStrength.value
  return (
    strength.length &&
    strength.uppercase &&
    strength.lowercase &&
    strength.number &&
    formData.value.newPassword === formData.value.confirmPassword
  )
})

// 驗證 Token
const verifyToken = async () => {
  if (!token.value) {
    verifying.value = false
    tokenValid.value = false
    tokenError.value = '無效的重置連結，請重新申請'
    return
  }

  try {
    // API 呼叫 - 無尾隨斜線
    const response = await apiClient.get('/auth/verify-reset-token', {
      params: { token: token.value }
    })

    if (response.data.valid) {
      tokenValid.value = true
      userEmail.value = response.data.email
    } else {
      tokenValid.value = false
      tokenError.value = '重置連結無效或已過期'
    }
  } catch (err) {
    tokenValid.value = false
    tokenError.value = apiErrorMessage(err, '重置連結無效或已過期')
    console.error('Token 驗證錯誤:', err)
  } finally {
    verifying.value = false
  }
}

// 提交重置密碼
const handleSubmit = async () => {
  error.value = ''
  isLoading.value = true

  try {
    // API 呼叫 - 無尾隨斜線
    await apiClient.post('/auth/reset-password', {
      token: token.value,
      new_password: formData.value.newPassword
    })

    // 重置成功
    resetSuccess.value = true
  } catch (err) {
    error.value = apiErrorMessage(err, '重置失敗，請稍後再試')
    console.error('重置密碼錯誤:', err)
  } finally {
    isLoading.value = false
  }
}

const goToLogin = () => {
  router.push('/login')
}

const goToForgotPassword = () => {
  router.push('/forgot-password')
}

// 頁面載入時驗證 Token
onMounted(() => {
  verifyToken()
})
</script>

<style scoped>
.form-alert {
  margin-bottom: var(--space-5);
}
</style>
