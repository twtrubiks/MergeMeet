<template>
  <!-- 驗證成功狀態 -->
  <AuthLayout v-if="verifySuccess" title="驗證成功">
    <InlineAlert tone="success">正在前往個人資料頁面...</InlineAlert>
  </AuthLayout>

  <!-- 驗證碼輸入表單 -->
  <AuthLayout v-else title="驗證您的 Email">
    <template #subtitle>
      <p>
        驗證碼已寄到 <strong>{{ userEmail }}</strong>
      </p>
    </template>

    <form @submit.prevent="handleVerify">
      <p class="field-label">請輸入 6 位數驗證碼</p>

      <!-- 6 位數驗證碼輸入框 -->
      <div class="code-inputs">
        <input
          v-for="i in 6"
          :key="i"
          :ref="
            (el) => {
              if (el) codeInputs[i - 1] = el
            }
          "
          v-model="codeDigits[i - 1]"
          type="text"
          inputmode="numeric"
          maxlength="1"
          :disabled="isLoading"
          :aria-label="`驗證碼第 ${i} 位，共 6 位`"
          class="control code-input"
          @input="handleCodeInput(i - 1, $event)"
          @keydown="handleKeyDown(i - 1, $event)"
          @paste="handlePaste"
          @focus="handleFocus(i - 1)"
        />
      </div>

      <!-- 錯誤訊息 -->
      <InlineAlert v-if="error" tone="error" class="form-alert">{{ error }}</InlineAlert>
      <InlineAlert v-if="resendSuccess" tone="success" class="form-alert">
        驗證碼已重新發送，請查收郵件
      </InlineAlert>

      <AnimatedButton
        type="submit"
        block
        :disabled="!isCodeComplete || isLoading"
        :loading="isLoading"
      >
        驗證 Email
      </AnimatedButton>
    </form>

    <template #footer>
      沒有收到郵件？請檢查垃圾郵件資料夾，或
      <span v-if="cooldownSeconds > 0">{{ cooldownSeconds }} 秒後可重新發送</span>
      <button
        v-else
        type="button"
        :disabled="isResending"
        class="text-link resend-btn"
        @click="handleResend"
      >
        {{ isResending ? '發送中...' : '重新發送驗證碼' }}
      </button>
    </template>
  </AuthLayout>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import AuthLayout from '@/components/layout/AuthLayout.vue'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'

const router = useRouter()
const userStore = useUserStore()

// 驗證碼相關
const codeDigits = ref(['', '', '', '', '', ''])
const codeInputs = ref([])

// 狀態
const isLoading = ref(false)
const isResending = ref(false)
const error = ref('')
const verifySuccess = ref(false)
const resendSuccess = ref(false)

// 60 秒冷卻倒計時
const cooldownSeconds = ref(0)
let cooldownTimer = null

// 計算屬性
const userEmail = computed(() => userStore.user?.email || '您的郵箱')
const isCodeComplete = computed(() => codeDigits.value.every((d) => d !== ''))
const verificationCode = computed(() => codeDigits.value.join(''))

// 處理驗證碼輸入
const handleCodeInput = (index, event) => {
  const value = event.target.value.replace(/\D/g, '')
  codeDigits.value[index] = value

  // 自動聚焦下一個輸入框
  if (value && index < 5) {
    codeInputs.value[index + 1]?.focus()
  }
}

// 處理鍵盤事件
const handleKeyDown = (index, event) => {
  // Backspace 時聚焦前一個輸入框
  if (event.key === 'Backspace' && !codeDigits.value[index] && index > 0) {
    codeInputs.value[index - 1]?.focus()
  }

  // 左箭頭
  if (event.key === 'ArrowLeft' && index > 0) {
    codeInputs.value[index - 1]?.focus()
  }

  // 右箭頭
  if (event.key === 'ArrowRight' && index < 5) {
    codeInputs.value[index + 1]?.focus()
  }
}

// 處理貼上
const handlePaste = (event) => {
  event.preventDefault()
  const pastedData = event.clipboardData.getData('text').replace(/\D/g, '')

  for (let i = 0; i < Math.min(pastedData.length, 6); i++) {
    codeDigits.value[i] = pastedData[i]
  }

  // 聚焦到最後一個填入的輸入框或第六個
  const lastIndex = Math.min(pastedData.length - 1, 5)
  if (lastIndex >= 0) {
    codeInputs.value[lastIndex]?.focus()
  }
}

// 處理聚焦
const handleFocus = (index) => {
  // 選中當前輸入框的內容
  codeInputs.value[index]?.select()
}

// 處理驗證
const handleVerify = async () => {
  if (!isCodeComplete.value || isLoading.value) return

  error.value = ''
  isLoading.value = true

  try {
    const success = await userStore.verifyEmail(verificationCode.value)

    if (success) {
      verifySuccess.value = true
      // 2 秒後導向個人資料頁
      setTimeout(() => {
        router.push('/profile')
      }, 2000)
    } else {
      error.value = userStore.error || '驗證失敗，請檢查驗證碼'
      // 清空驗證碼輸入
      codeDigits.value = ['', '', '', '', '', '']
      codeInputs.value[0]?.focus()
    }
  } finally {
    isLoading.value = false
  }
}

// 啟動冷卻倒計時
const startCooldown = () => {
  cooldownSeconds.value = 60
  cooldownTimer = setInterval(() => {
    cooldownSeconds.value--
    if (cooldownSeconds.value <= 0) {
      clearInterval(cooldownTimer)
    }
  }, 1000)
}

// 處理重新發送
const handleResend = async () => {
  if (cooldownSeconds.value > 0 || isResending.value) return

  isResending.value = true
  resendSuccess.value = false
  error.value = ''

  try {
    const success = await userStore.resendVerification()

    if (success) {
      resendSuccess.value = true
      startCooldown()

      // 3 秒後隱藏成功訊息
      setTimeout(() => {
        resendSuccess.value = false
      }, 3000)
    } else {
      error.value = userStore.error || '重新發送失敗'
    }
  } finally {
    isResending.value = false
  }
}

// 生命週期
onMounted(() => {
  // 檢查用戶是否已登入
  if (!userStore.isAuthenticated) {
    router.push('/login')
    return
  }

  // 檢查是否已驗證
  if (userStore.user?.email_verified) {
    router.push('/profile')
    return
  }

  // 自動聚焦第一個輸入框
  setTimeout(() => {
    codeInputs.value[0]?.focus()
  }, 100)
})

onUnmounted(() => {
  if (cooldownTimer) {
    clearInterval(cooldownTimer)
  }
})
</script>

<style scoped>
.form-alert {
  margin-bottom: var(--space-5);
}

.code-inputs {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: var(--space-2);
  margin-bottom: var(--space-6);
}

.code-input {
  height: 56px;
  padding: 0;
  text-align: center;
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
}

.resend-btn {
  border: none;
  background: none;
  cursor: pointer;
}
</style>
