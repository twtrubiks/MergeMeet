<template>
  <AuthLayout title="歡迎回來" subtitle="登入後繼續認識新朋友">
    <!-- 鎖定警告：鎖的是單一帳號，表單保留，可以改用其他帳號登入 -->
    <InlineAlert v-if="isLocked" tone="error" class="form-alert">
      <strong>帳號已暫時鎖定</strong>
      <div class="lockout-email">{{ lockedEmail }}</div>
      <div>
        請於 <strong class="countdown">{{ formatCountdown(lockoutCountdown) }}</strong> 後再試
      </div>
      <div>可以改用其他帳號登入，或使用下方的「忘記密碼」</div>
    </InlineAlert>

    <form @submit.prevent="handleLogin">
      <!-- Email -->
      <FloatingInput
        id="email"
        v-model="formData.email"
        label="Email"
        type="email"
        autocomplete="email"
        :disabled="isLoading"
        :required="true"
      />

      <!-- 密碼 -->
      <FloatingInput
        id="password"
        v-model="formData.password"
        label="密碼"
        type="password"
        autocomplete="current-password"
        :disabled="isLoading"
        :required="true"
        :error="error"
        :show-password-toggle="true"
      />

      <!-- 剩餘嘗試次數警告 -->
      <InlineAlert v-if="showAttemptsWarning" tone="warning" class="form-alert">
        剩餘 {{ loginLimitInfo.remainingAttempts }} 次嘗試機會
      </InlineAlert>

      <AnimatedButton type="submit" block :disabled="!isFormValid" :loading="isLoading">
        登入
      </AnimatedButton>
    </form>

    <p class="forgot-link">
      <router-link to="/forgot-password" class="text-link">忘記密碼？</router-link>
    </p>

    <template #footer>
      還沒有帳號？<router-link to="/register" class="text-link">立即註冊</router-link>
    </template>
  </AuthLayout>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { resetRedirectFlag } from '@/api/client'
import { discreteMessage } from '@/utils/discreteApi'
import AuthLayout from '@/components/layout/AuthLayout.vue'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import FloatingInput from '@/components/ui/FloatingInput.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'

const router = useRouter()
const userStore = useUserStore()

// 表單資料
const formData = ref({
  email: '',
  password: ''
})

// 錯誤訊息
const error = ref('')

// 載入狀態
const isLoading = computed(() => userStore.isLoading)

// 登入限制狀態
const loginLimitInfo = computed(() => userStore.loginLimitInfo)
const isLocked = computed(() => loginLimitInfo.value.isLocked)

// 被鎖定的是哪個帳號（鎖定以 Email 為單位）
const lockedEmail = ref('')
const normalizeEmail = (email) => (email || '').trim().toLowerCase()
const isCurrentEmailLocked = computed(
  () => isLocked.value && normalizeEmail(formData.value.email) === lockedEmail.value
)

// 倒計時相關
const lockoutCountdown = ref(0)
let countdownTimer = null

// 是否顯示剩餘次數警告（少於等於 3 次時顯示）
const showAttemptsWarning = computed(() => {
  const remaining = loginLimitInfo.value.remainingAttempts
  return remaining !== null && remaining <= 3 && remaining > 0
})

// 格式化倒計時（分:秒）
const formatCountdown = (seconds) => {
  const mins = Math.floor(seconds / 60)
  const secs = seconds % 60
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

// 開始倒計時
const startCountdown = (seconds) => {
  lockoutCountdown.value = seconds
  clearInterval(countdownTimer)

  countdownTimer = setInterval(() => {
    lockoutCountdown.value--
    if (lockoutCountdown.value <= 0) {
      clearInterval(countdownTimer)
      // 重置鎖定狀態
      userStore.resetLoginLimitInfo()
    }
  }, 1000)
}

// 監聽鎖定狀態變化
watch(
  () => loginLimitInfo.value.lockoutSeconds,
  (newVal) => {
    if (newVal > 0) {
      startCountdown(newVal)
    } else {
      // 鎖定解除，或改用其他帳號重新嘗試：停掉倒數，免得歸零時把新的登入狀態清掉
      clearInterval(countdownTimer)
    }
  }
)

// 重置登入跳轉旗標，避免 client.js 中 isRedirectingToLogin 永久卡在 true
onMounted(() => {
  resetRedirectFlag()
})

// 清理定時器
onUnmounted(() => {
  clearInterval(countdownTimer)
})

// 表單驗證
const isFormValid = computed(() => {
  return formData.value.email && formData.value.password && !isCurrentEmailLocked.value
})

/**
 * 處理登入
 */
const handleLogin = async () => {
  error.value = ''
  const attemptedEmail = normalizeEmail(formData.value.email)

  // 呼叫 API
  const success = await userStore.login({
    email: formData.value.email,
    password: formData.value.password
  })

  if (success) {
    // 寬限期內登入觸發帳號復原（取消刪除程序）
    if (userStore.accountRestored) {
      discreteMessage.success('帳號已成功復原，歡迎回來！')
    }
    // 登入成功，由路由守衛導向探索頁或管理後台
    router.push('/')
  } else {
    if (userStore.loginLimitInfo.isLocked) {
      // 鎖定資訊由上方的警告區塊呈現，欄位下方不重複顯示
      lockedEmail.value = attemptedEmail
    } else {
      error.value = userStore.error
    }
  }
}
</script>

<style scoped>
.form-alert {
  margin-bottom: var(--space-5);
}

.lockout-email {
  word-break: break-all;
}

.countdown {
  font-variant-numeric: tabular-nums;
}

.forgot-link {
  margin-top: var(--space-4);
  font-size: var(--font-size-sm);
}
</style>
