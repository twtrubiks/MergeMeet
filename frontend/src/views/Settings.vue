<template>
  <div class="page page--narrow">
    <PageHeader title="設定" subtitle="配對偏好與帳號安全" />

    <n-tabs v-model:value="activeTab" type="line" animated>
      <!-- Tab 1: 配對設定（預設） -->
      <n-tab-pane name="matching" tab="配對設定">
        <HeartLoader v-if="preferenceLoading" text="載入設定..." />

        <form v-else class="card" @submit.prevent="handleSavePreferences">
          <!-- 年齡範圍 -->
          <fieldset class="field">
            <legend class="field-label">年齡範圍</legend>
            <div class="age-range">
              <input
                v-model.number="preferences.minAge"
                class="control"
                type="number"
                min="18"
                max="99"
                aria-label="最小年齡"
                :disabled="preferenceSaving"
              />
              <span aria-hidden="true">至</span>
              <input
                v-model.number="preferences.maxAge"
                class="control"
                type="number"
                min="18"
                max="99"
                aria-label="最大年齡"
                :disabled="preferenceSaving"
              />
              <span>歲</span>
            </div>
            <p v-if="ageRangeError" class="field-error">{{ ageRangeError }}</p>
          </fieldset>

          <!-- 最大距離 -->
          <div class="field">
            <div class="distance-header">
              <label class="field-label" for="max-distance">最大距離</label>
              <output class="distance-value" for="max-distance">
                {{ preferences.maxDistance }} 公里
              </output>
            </div>
            <input
              id="max-distance"
              v-model.number="preferences.maxDistance"
              class="distance-slider"
              type="range"
              min="1"
              max="500"
              :disabled="preferenceSaving"
            />
            <div class="distance-marks" aria-hidden="true">
              <span>1 公里</span>
              <span>500 公里</span>
            </div>
          </div>

          <!-- 性別偏好 -->
          <fieldset class="field">
            <legend class="field-label">想認識的對象</legend>
            <div class="gender-options">
              <label
                v-for="option in genderOptions"
                :key="option.value"
                class="gender-option"
                :class="{ active: preferences.genderPreference === option.value }"
              >
                <input
                  v-model="preferences.genderPreference"
                  class="sr-only"
                  type="radio"
                  name="gender-preference"
                  :value="option.value"
                  :disabled="preferenceSaving"
                />
                <Icon :name="option.iconName" size="md" decorative />
                {{ option.label }}
              </label>
            </div>
          </fieldset>

          <InlineAlert v-if="preferenceError" tone="error">{{ preferenceError }}</InlineAlert>
          <InlineAlert v-if="preferenceSaveSuccess" tone="success">偏好設定已儲存</InlineAlert>

          <div class="form-actions">
            <AnimatedButton
              type="submit"
              :disabled="!isPreferenceValid || preferenceSaving"
              :loading="preferenceSaving"
            >
              儲存偏好
            </AnimatedButton>
          </div>
        </form>
      </n-tab-pane>

      <!-- Tab 2: 帳號安全 -->
      <n-tab-pane name="security" tab="帳號安全">
        <!-- 修改密碼 -->
        <section class="card">
          <h2 class="section-title">修改密碼</h2>

          <div v-if="changeSuccess" class="done-state">
            <InlineAlert tone="success">密碼已修改，通知郵件已寄到您的信箱</InlineAlert>
            <p class="redirect-text">{{ redirectCountdown }} 秒後前往登入頁</p>
            <AnimatedButton block @click="goToLogin">立即登入</AnimatedButton>
          </div>

          <form v-else @submit.prevent="handleChangePassword">
            <FloatingInput
              id="current-password"
              v-model="formData.currentPassword"
              label="當前密碼"
              type="password"
              autocomplete="current-password"
              :disabled="isLoading"
              :required="true"
              :error="currentPasswordError"
            />
            <FloatingInput
              id="new-password"
              v-model="formData.newPassword"
              label="新密碼"
              type="password"
              autocomplete="new-password"
              :disabled="isLoading"
              :required="true"
            />
            <PasswordRules v-if="formData.newPassword" :strength="passwordStrength" />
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

            <InlineAlert v-if="generalError" tone="error">{{ generalError }}</InlineAlert>

            <div class="form-actions">
              <AnimatedButton
                type="submit"
                :disabled="!isFormValid || isLoading"
                :loading="isLoading"
              >
                修改密碼
              </AnimatedButton>
            </div>
          </form>
        </section>

        <!-- 其他功能連結 -->
        <nav class="list-card settings-links" aria-label="安全相關頁面">
          <router-link to="/blocked" class="list-row">
            <Icon name="shield" size="md" decorative class="link-icon" />
            <span class="link-text">封鎖名單</span>
            <Icon name="chevron-forward" size="sm" decorative class="link-arrow" />
          </router-link>
          <router-link to="/my-reports" class="list-row">
            <Icon name="clipboard" size="md" decorative class="link-icon" />
            <span class="link-text">舉報與申訴紀錄</span>
            <Icon name="chevron-forward" size="sm" decorative class="link-arrow" />
          </router-link>
        </nav>

        <!-- 刪除帳號 -->
        <section class="card">
          <h2 class="section-title">刪除帳號</h2>

          <div v-if="deleteSuccess" class="done-state">
            <InlineAlert tone="success">帳號已排定刪除，30 天內重新登入即可復原</InlineAlert>
            <p class="redirect-text">{{ deleteRedirectCountdown }} 秒後前往登入頁</p>
          </div>

          <template v-else>
            <p class="delete-description">
              刪除後帳號會停用 30
              天，期間重新登入即可復原。逾期後，個人資料、配對與聊天記錄會永久刪除，無法恢復。
            </p>

            <!-- 確認表單（點擊按鈕後展開） -->
            <form v-if="showDeleteForm" class="delete-form" @submit.prevent="handleDeleteAccount">
              <FloatingInput
                id="delete-password"
                v-model="deletePassword"
                label="輸入密碼確認"
                type="password"
                autocomplete="current-password"
                :disabled="deleteLoading"
                :required="true"
                :error="deletePasswordError"
              />
              <div class="form-actions">
                <AnimatedButton variant="secondary" :disabled="deleteLoading" @click="cancelDelete">
                  取消
                </AnimatedButton>
                <AnimatedButton
                  type="submit"
                  variant="danger"
                  :disabled="!deletePassword || deleteLoading"
                  :loading="deleteLoading"
                >
                  確認刪除
                </AnimatedButton>
              </div>
            </form>

            <AnimatedButton v-else variant="danger-outline" @click="showDeleteForm = true">
              刪除我的帳號
            </AnimatedButton>
          </template>
        </section>
      </n-tab-pane>
    </n-tabs>
  </div>
</template>

<script setup>
import { apiErrorMessage } from '@/utils/apiError'
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { NTabs, NTabPane, useDialog } from 'naive-ui'
import { useUserStore } from '@/stores/user'
import { useProfileStore } from '@/stores/profile'
import { authAPI } from '@/api/auth'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import FloatingInput from '@/components/ui/FloatingInput.vue'
import HeartLoader from '@/components/ui/HeartLoader.vue'
import Icon from '@/components/ui/Icon.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import PasswordRules from '@/components/ui/PasswordRules.vue'
import { useFormDirty } from '@/composables/useFormDirty'

// Tab 狀態
const activeTab = ref('matching')

const router = useRouter()
const userStore = useUserStore()
const profileStore = useProfileStore()
const dialog = useDialog()

// 表單資料
const formData = ref({
  currentPassword: '',
  newPassword: '',
  confirmPassword: ''
})

// 狀態管理
const isLoading = ref(false)
const changeSuccess = ref(false)
const currentPasswordError = ref('')
const generalError = ref('')

// 倒計時
const redirectCountdown = ref(5)
let countdownTimer = null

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
    formData.value.currentPassword &&
    strength.length &&
    strength.uppercase &&
    strength.lowercase &&
    strength.number &&
    formData.value.newPassword === formData.value.confirmPassword
  )
})

// 處理密碼修改
const handleChangePassword = async () => {
  currentPasswordError.value = ''
  generalError.value = ''
  isLoading.value = true

  try {
    await authAPI.changePassword({
      current_password: formData.value.currentPassword,
      new_password: formData.value.newPassword
    })

    // 成功
    changeSuccess.value = true
    startRedirectCountdown()
  } catch (err) {
    const detail = apiErrorMessage(err, '')

    // 區分錯誤類型
    if (detail.includes('當前密碼錯誤')) {
      currentPasswordError.value = '當前密碼錯誤'
    } else if (detail.includes('不能與當前密碼相同')) {
      generalError.value = '新密碼不能與當前密碼相同'
    } else {
      generalError.value = detail || '修改失敗，請稍後再試'
    }

    console.error('修改密碼錯誤:', err)
  } finally {
    isLoading.value = false
  }
}

// 開始倒計時並自動跳轉
const startRedirectCountdown = () => {
  countdownTimer = setInterval(() => {
    redirectCountdown.value--
    if (redirectCountdown.value <= 0) {
      clearInterval(countdownTimer)
      goToLogin()
    }
  }, 1000)
}

// 導向登入頁
const goToLogin = () => {
  // 改密碼成功時後端已撤銷所有 token 並清除 Cookie，只需清本地狀態；
  // 再呼叫 logout API 只會得到 401 並跳出「登入已過期」的提示
  userStore.clearTokens()
  router.push('/login')
}

// ==================== 刪除帳號 ====================

const showDeleteForm = ref(false)
const deletePassword = ref('')
const deletePasswordError = ref('')
const deleteLoading = ref(false)
const deleteSuccess = ref(false)
const deleteRedirectCountdown = ref(5)
let deleteCountdownTimer = null

// 取消刪除，收合表單
const cancelDelete = () => {
  showDeleteForm.value = false
  deletePassword.value = ''
  deletePasswordError.value = ''
}

// 處理刪除帳號（二次確認對話框）
const handleDeleteAccount = () => {
  deletePasswordError.value = ''

  dialog.warning({
    title: '刪除帳號',
    content: '確定要刪除帳號嗎？帳號將於 30 天後永久刪除，期間重新登入即可復原。',
    positiveText: '確定刪除',
    negativeText: '取消',
    onPositiveClick: async () => {
      deleteLoading.value = true
      const success = await userStore.deleteAccount(deletePassword.value)
      deleteLoading.value = false

      if (success) {
        // Token 已清除（後端使所有 Token 失效），顯示成功狀態後跳轉
        deleteSuccess.value = true
        startDeleteRedirectCountdown()
      } else {
        const detail = userStore.error || ''
        if (detail.includes('密碼錯誤')) {
          deletePasswordError.value = '密碼錯誤'
        } else {
          deletePasswordError.value = detail || '刪除失敗，請稍後再試'
        }
      }
    }
  })
}

// 刪除成功後倒計時跳轉至登入頁
const startDeleteRedirectCountdown = () => {
  deleteCountdownTimer = setInterval(() => {
    deleteRedirectCountdown.value--
    if (deleteRedirectCountdown.value <= 0) {
      clearInterval(deleteCountdownTimer)
      router.push('/login')
    }
  }, 1000)
}

// ==================== 配對偏好設定 ====================

// 偏好設定狀態
const preferences = ref({
  minAge: 18,
  maxAge: 50,
  maxDistance: 50,
  genderPreference: 'all'
})

// 原始偏好設定（用於髒狀態檢測）
const originalPreferences = ref({
  minAge: 18,
  maxAge: 50,
  maxDistance: 50,
  genderPreference: 'all'
})

// 表單髒狀態追蹤
const { isDirty: isPreferencesDirty, setClean: setPreferencesClean } = useFormDirty(
  preferences,
  originalPreferences,
  {
    confirmMessage: '您的配對偏好有未儲存的變更，確定要離開嗎？'
  }
)

const preferenceLoading = ref(false)
const preferenceSaving = ref(false)
const preferenceError = ref('')
const preferenceSaveSuccess = ref(false)

// 性別選項
const genderOptions = [
  { value: 'male', label: '男性', iconName: 'male' },
  { value: 'female', label: '女性', iconName: 'female' },
  { value: 'both', label: '男女皆可', iconName: 'male-female' },
  { value: 'all', label: '不限', iconName: 'heart' }
]

// 年齡範圍驗證
const ageRangeError = computed(() => {
  if (preferences.value.minAge > preferences.value.maxAge) {
    return '最小年齡不能大於最大年齡'
  }
  if (preferences.value.minAge < 18 || preferences.value.maxAge > 99) {
    return '年齡範圍必須在 18-99 歲之間'
  }
  return ''
})

// 偏好設定驗證
const isPreferenceValid = computed(() => {
  return (
    !ageRangeError.value &&
    preferences.value.minAge >= 18 &&
    preferences.value.maxAge <= 99 &&
    preferences.value.maxDistance >= 1 &&
    preferences.value.maxDistance <= 500
  )
})

// 載入偏好設定
const loadPreferences = async () => {
  preferenceLoading.value = true
  try {
    await profileStore.fetchProfile()
    if (profileStore.profile) {
      const loadedPrefs = {
        minAge: profileStore.profile.min_age_preference || 18,
        maxAge: profileStore.profile.max_age_preference || 50,
        maxDistance: profileStore.profile.max_distance_km || 50,
        genderPreference: profileStore.profile.gender_preference || 'all'
      }
      preferences.value = { ...loadedPrefs }
      // 儲存原始值用於髒狀態檢測
      originalPreferences.value = { ...loadedPrefs }
    }
  } catch (err) {
    preferenceError.value = '載入偏好設定失敗'
    console.error('載入偏好設定錯誤:', err)
  } finally {
    preferenceLoading.value = false
  }
}

// 儲存偏好設定
const handleSavePreferences = async () => {
  if (!isPreferenceValid.value) return

  preferenceError.value = ''
  preferenceSaveSuccess.value = false
  preferenceSaving.value = true

  try {
    await profileStore.updateProfile({
      min_age_preference: preferences.value.minAge,
      max_age_preference: preferences.value.maxAge,
      max_distance_km: preferences.value.maxDistance,
      gender_preference: preferences.value.genderPreference
    })

    preferenceSaveSuccess.value = true
    // 標記表單為乾淨狀態
    setPreferencesClean()
    // 3 秒後隱藏成功訊息
    setTimeout(() => {
      preferenceSaveSuccess.value = false
    }, 3000)
  } catch (err) {
    preferenceError.value = apiErrorMessage(err, '儲存失敗，請稍後再試')
    console.error('儲存偏好設定錯誤:', err)
  } finally {
    preferenceSaving.value = false
  }
}

// 頁面載入時取得偏好設定
onMounted(() => {
  loadPreferences()
})

// 清理定時器
onUnmounted(() => {
  if (countdownTimer) {
    clearInterval(countdownTimer)
  }
  if (deleteCountdownTimer) {
    clearInterval(deleteCountdownTimer)
  }
})
</script>

<style scoped>
fieldset {
  border: none;
  min-width: 0;
}

/* === 年齡範圍 === */
.age-range {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  color: var(--color-text-secondary);
}

.age-range .control {
  max-width: 120px;
}

/* === 最大距離 === */
.distance-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
}

.distance-value {
  font-weight: var(--font-weight-bold);
  color: var(--color-primary-700);
}

.distance-slider {
  display: block;
  width: 100%;
  height: var(--touch-target-min);
  accent-color: var(--color-primary-600);
  cursor: pointer;
}

.distance-slider:disabled {
  cursor: not-allowed;
}

.distance-marks {
  display: flex;
  justify-content: space-between;
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
}

/* === 性別偏好 === */
.gender-options {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: var(--space-3);
}

.gender-option {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  min-height: 48px;
  padding: var(--space-3);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-weight: var(--font-weight-medium);
  cursor: pointer;
  transition:
    border-color var(--duration-normal),
    background-color var(--duration-normal);
}

.gender-option:hover {
  border-color: var(--color-primary-300);
}

.gender-option.active {
  border-color: var(--color-primary-600);
  background: var(--color-primary-50);
  color: var(--color-primary-700);
}

.gender-option:focus-within {
  outline: 3px solid var(--color-primary-600);
  outline-offset: 2px;
}

/* === 其他功能連結 === */
.settings-links {
  margin: var(--space-4) 0;
}

.settings-links .list-row {
  color: var(--color-text-primary);
  text-decoration: none;
}

.link-icon {
  color: var(--color-primary-600);
}

.link-text {
  flex: 1;
  font-weight: var(--font-weight-medium);
}

.link-arrow {
  color: var(--color-text-muted);
}

/* === 完成狀態與刪除帳號 === */
.redirect-text {
  margin: var(--space-4) 0;
  text-align: center;
  color: var(--color-text-muted);
}

.delete-description {
  margin-bottom: var(--space-5);
  color: var(--color-text-secondary);
}
</style>
