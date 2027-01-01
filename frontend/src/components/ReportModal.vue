<template>
  <BaseModal :show="show" title="舉報用戶" @close="handleClose">
    <p class="intro">請提供詳細的舉報理由，協助我們建立更安全的社群環境。</p>

    <!-- 舉報類型 -->
    <div class="field">
      <label for="report-type" class="field-label">舉報類型 *</label>
      <select id="report-type" v-model="reportType" class="control" :disabled="loading">
        <option value="">請選擇舉報類型</option>
        <option value="INAPPROPRIATE">不當內容或行為</option>
        <option value="HARASSMENT">騷擾或霸凌</option>
        <option value="FAKE">假帳號或冒充</option>
        <option value="SCAM">詐騙或欺詐</option>
        <option value="OTHER">其他</option>
      </select>
    </div>

    <!-- 舉報原因 -->
    <div class="field">
      <label for="reason" class="field-label">詳細原因 *（至少 10 字）</label>
      <textarea
        id="reason"
        v-model="reason"
        class="control"
        rows="4"
        placeholder="請詳細描述舉報原因..."
        :disabled="loading"
        maxlength="1000"
      ></textarea>
      <small class="field-hint field-hint--end">{{ reason.length }} / 1000</small>
    </div>

    <!-- 證據說明 (選填) -->
    <div class="field">
      <label for="evidence" class="field-label">證據說明（選填）</label>
      <textarea
        id="evidence"
        v-model="evidence"
        class="control"
        rows="3"
        placeholder="如有相關證據或截圖，請說明..."
        :disabled="loading"
        maxlength="2000"
      ></textarea>
      <small class="field-hint field-hint--end">{{ evidence.length }} / 2000</small>
    </div>

    <InlineAlert v-if="error" tone="error">{{ error }}</InlineAlert>
    <InlineAlert v-if="success" tone="success">舉報已送出，感謝您的協助！</InlineAlert>

    <template #footer>
      <AnimatedButton variant="secondary" :disabled="loading" @click="handleClose">
        取消
      </AnimatedButton>
      <AnimatedButton
        variant="danger"
        :disabled="!canSubmit"
        :loading="loading"
        @click="handleSubmit"
      >
        送出舉報
      </AnimatedButton>
    </template>
  </BaseModal>
</template>

<script setup>
import { apiErrorMessage } from '@/utils/apiError'
import { ref, computed, watch } from 'vue'
import { useSafetyStore } from '@/stores/safety'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'

const props = defineProps({
  show: {
    type: Boolean,
    required: true
  },
  reportedUser: {
    type: Object,
    default: null
  }
})

const emit = defineEmits(['close', 'reported'])

const safetyStore = useSafetyStore()

// 表單資料
const reportType = ref('')
const reason = ref('')
const evidence = ref('')
const loading = ref(false)
const error = ref(null)
const success = ref(false)
let closeTimer = null

// 表單驗證
const canSubmit = computed(() => {
  return reportType.value && reason.value.length >= 10 && !loading.value && !success.value
})

// 處理送出
const handleSubmit = async () => {
  if (!canSubmit.value || !props.reportedUser) return

  loading.value = true
  error.value = null

  try {
    await safetyStore.reportUser({
      reported_user_id: props.reportedUser.user_id,
      report_type: reportType.value,
      reason: reason.value,
      evidence: evidence.value || null
    })

    success.value = true
    emit('reported')

    // 2 秒後自動關閉
    closeTimer = setTimeout(() => {
      handleClose()
    }, 2000)
  } catch (err) {
    error.value = apiErrorMessage(err, '舉報失敗，請稍後再試')
  } finally {
    loading.value = false
  }
}

// 處理關閉
const handleClose = () => {
  if (loading.value) return
  emit('close')
}

// 重置表單
const resetForm = () => {
  reportType.value = ''
  reason.value = ''
  evidence.value = ''
  error.value = null
  success.value = false
  if (closeTimer) {
    clearTimeout(closeTimer)
    closeTimer = null
  }
}

// 監聽 show 變化，重置表單
watch(
  () => props.show,
  (newVal) => {
    if (newVal) {
      resetForm()
    }
  }
)
</script>

<style scoped>
.intro {
  margin-bottom: var(--space-5);
  color: var(--color-text-secondary);
}
</style>
