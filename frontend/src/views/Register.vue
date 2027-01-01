<template>
  <AuthLayout title="加入 MergeMeet" subtitle="建立帳號，從共同興趣開始認識人">
    <form @submit.prevent="handleRegister">
      <!-- Email -->
      <FloatingInput
        id="email"
        v-model="formData.email"
        label="Email"
        type="email"
        :disabled="isLoading"
        :required="true"
      />

      <!-- 密碼 -->
      <FloatingInput
        id="password"
        v-model="formData.password"
        label="密碼"
        type="password"
        class="password-field"
        :disabled="isLoading"
        :required="true"
        :show-password-toggle="true"
      />
      <div class="password-strength" aria-hidden="true">
        <div class="strength-bar" :class="passwordStrengthClass"></div>
      </div>
      <small class="field-hint password-hint">必須包含大小寫字母和數字，至少 8 個字元</small>

      <!-- 確認密碼 -->
      <FloatingInput
        id="confirmPassword"
        v-model="formData.confirmPassword"
        label="確認密碼"
        type="password"
        :disabled="isLoading"
        :required="true"
        :error="passwordMismatchError"
        :show-password-toggle="true"
      />

      <!-- 出生日期 -->
      <div class="field">
        <label for="dateOfBirth" class="field-label">出生日期</label>
        <input
          id="dateOfBirth"
          v-model="formData.date_of_birth"
          type="date"
          class="control"
          required
          :disabled="isLoading"
          :max="maxDate"
        />
        <small class="field-hint">必須年滿 18 歲</small>
      </div>

      <!-- 錯誤訊息 -->
      <InlineAlert v-if="error" tone="error" class="form-alert">{{ error }}</InlineAlert>

      <AnimatedButton type="submit" block :disabled="!isFormValid" :loading="isLoading">
        註冊
      </AnimatedButton>
    </form>

    <template #footer>
      已有帳號？<router-link to="/login" class="text-link">立即登入</router-link>
    </template>
  </AuthLayout>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import AuthLayout from '@/components/layout/AuthLayout.vue'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import FloatingInput from '@/components/ui/FloatingInput.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'

const router = useRouter()
const userStore = useUserStore()

// 表單資料
const formData = ref({
  email: '',
  password: '',
  confirmPassword: '',
  date_of_birth: ''
})

// 錯誤訊息
const error = ref('')

// 載入狀態
const isLoading = computed(() => userStore.isLoading)

// 計算 18 年前的日期（用於日期選擇器的最大值）
const maxDate = computed(() => {
  const date = new Date()
  date.setFullYear(date.getFullYear() - 18)
  return date.toISOString().split('T')[0]
})

// 密碼強度計算
const passwordStrength = computed(() => {
  const password = formData.value.password
  if (!password) return 0

  let strength = 0
  if (password.length >= 8) strength++
  if (/[A-Z]/.test(password)) strength++
  if (/[a-z]/.test(password)) strength++
  if (/\d/.test(password)) strength++
  if (/[^A-Za-z0-9]/.test(password)) strength++

  return strength
})

const passwordStrengthClass = computed(() => {
  const strength = passwordStrength.value
  if (strength <= 1) return 'weak'
  if (strength <= 3) return 'medium'
  return 'strong'
})

// 密碼不匹配錯誤
const passwordMismatchError = computed(() => {
  if (!formData.value.confirmPassword) return ''
  if (formData.value.password !== formData.value.confirmPassword) {
    return '密碼不一致'
  }
  return ''
})

// 表單驗證
const isFormValid = computed(() => {
  return (
    formData.value.email &&
    formData.value.password.length >= 8 &&
    formData.value.password === formData.value.confirmPassword &&
    formData.value.date_of_birth &&
    passwordStrength.value >= 3
  )
})

/**
 * 處理註冊
 */
const handleRegister = async () => {
  error.value = ''

  // 驗證密碼一致
  if (formData.value.password !== formData.value.confirmPassword) {
    error.value = '密碼不一致'
    return
  }

  // 驗證密碼強度
  const password = formData.value.password
  if (!/[A-Z]/.test(password)) {
    error.value = '密碼必須包含至少一個大寫字母'
    return
  }
  if (!/[a-z]/.test(password)) {
    error.value = '密碼必須包含至少一個小寫字母'
    return
  }
  if (!/\d/.test(password)) {
    error.value = '密碼必須包含至少一個數字'
    return
  }

  // 呼叫 API
  const success = await userStore.register({
    email: formData.value.email,
    password: formData.value.password,
    date_of_birth: formData.value.date_of_birth
  })

  if (success) {
    // 註冊成功，導向 Email 驗證頁面
    router.push('/verify-email')
  } else {
    // 顯示錯誤訊息
    error.value = userStore.error
  }
}
</script>

<style scoped>
.form-alert {
  margin-bottom: var(--space-5);
}

.password-field {
  margin-bottom: var(--space-2);
}

.password-strength {
  height: 4px;
  border-radius: var(--radius-full);
  background: var(--color-border-light);
  overflow: hidden;
}

.password-hint {
  margin-bottom: var(--space-6);
}

.strength-bar {
  height: 100%;
  border-radius: inherit;
  transition:
    width var(--duration-slow),
    background-color var(--duration-slow);
}

.strength-bar.weak {
  width: 33%;
  background: var(--color-danger);
}

.strength-bar.medium {
  width: 66%;
  background: var(--color-warning-dot);
}

.strength-bar.strong {
  width: 100%;
  background: var(--color-success);
}
</style>
