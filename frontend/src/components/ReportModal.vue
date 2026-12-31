<template>
  <Transition name="modal">
    <div
      v-if="show"
      class="modal-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="舉報用戶"
      @click="handleClose"
      @keydown.escape="handleClose"
    >
      <div class="modal-content" @click.stop>
        <div class="modal-header">
          <h2>舉報用戶</h2>
          <button class="close-btn" aria-label="關閉舉報視窗" @click="handleClose">
            <Icon name="close" size="md" decorative />
          </button>
        </div>

        <div class="modal-body">
          <p class="warning-text">請提供詳細的舉報理由，協助我們建立更安全的社群環境。</p>

          <!-- 舉報類型 -->
          <div class="form-group">
            <label for="report-type">舉報類型 *</label>
            <select id="report-type" v-model="reportType" class="form-control" :disabled="loading">
              <option value="">請選擇舉報類型</option>
              <option value="INAPPROPRIATE">不當內容或行為</option>
              <option value="HARASSMENT">騷擾或霸凌</option>
              <option value="FAKE">假帳號或冒充</option>
              <option value="SCAM">詐騙或欺詐</option>
              <option value="OTHER">其他</option>
            </select>
          </div>

          <!-- 舉報原因 -->
          <div class="form-group">
            <label for="reason">詳細原因 * (至少 10 字)</label>
            <textarea
              id="reason"
              v-model="reason"
              class="form-control"
              rows="4"
              placeholder="請詳細描述舉報原因..."
              :disabled="loading"
              maxlength="1000"
            ></textarea>
            <div class="char-count">{{ reason.length }} / 1000</div>
          </div>

          <!-- 證據說明 (選填) -->
          <div class="form-group">
            <label for="evidence">證據說明 (選填)</label>
            <textarea
              id="evidence"
              v-model="evidence"
              class="form-control"
              rows="3"
              placeholder="如有相關證據或截圖，請說明..."
              :disabled="loading"
              maxlength="2000"
            ></textarea>
            <div class="char-count">{{ evidence.length }} / 2000</div>
          </div>

          <!-- 錯誤訊息 -->
          <div v-if="error" class="error-message">
            <Icon name="close" size="sm" decorative /> {{ error }}
          </div>

          <!-- 成功訊息 -->
          <div v-if="success" class="success-message">
            <Icon name="check-circle" size="sm" decorative /> 舉報已送出，感謝您的協助！
          </div>
        </div>

        <div class="modal-footer">
          <button class="btn btn-cancel" :disabled="loading" @click="handleClose">取消</button>
          <button class="btn btn-report" :disabled="!canSubmit || loading" @click="handleSubmit">
            {{ loading ? '送出中...' : '送出舉報' }}
          </button>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup>
import { apiErrorMessage } from '@/utils/apiError'
import { ref, computed, watch } from 'vue'
import { useSafetyStore } from '@/stores/safety'
import Icon from '@/components/ui/Icon.vue'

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
/* Modal 遮罩 */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background: rgba(0, 0, 0, 0.6);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: 20px;
}

/* Modal 內容 */
.modal-content {
  background: white;
  border-radius: var(--radius-xl);
  max-width: min(500px, calc(100vw - 40px));
  width: 100%;
  max-height: 90vh;
  overflow-y: auto;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.2);
}

/* Modal 標題 */
.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-6) var(--space-6) var(--space-4);
  border-bottom: 1px solid var(--color-border-light);
}

.modal-header h2 {
  font-size: var(--font-size-2xl);
  font-weight: 700;
  color: var(--color-text-primary);
  margin: 0;
}

.close-btn {
  background: none;
  border: none;
  font-size: var(--font-size-3xl);
  color: var(--color-text-muted);
  cursor: pointer;
  padding: 0;
  min-width: var(--touch-target-min);
  min-height: var(--touch-target-min);
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  transition: all 0.2s ease;
}

.close-btn:hover {
  background: var(--color-background-light);
  color: var(--color-text-muted);
}

/* Modal 內容區 */
.modal-body {
  padding: var(--space-6);
}

.warning-text {
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
  margin-bottom: var(--space-5);
  padding: var(--space-3);
  background: #fff3e0;
  border-left: 3px solid #ff9800;
  border-radius: 4px;
}

/* 表單群組 */
.form-group {
  margin-bottom: var(--space-5);
}

.form-group label {
  display: block;
  font-size: var(--font-size-sm);
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: var(--space-2);
}

.form-control {
  width: 100%;
  padding: var(--space-3);
  border: 2px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: var(--font-size-sm);
  font-family: inherit;
  transition: border-color 0.2s ease;
}

.form-control:focus {
  outline: none;
  border-color: var(--color-like);
  box-shadow: 0 0 0 3px rgba(255, 107, 107, 0.2);
}

.form-control:disabled {
  background: var(--color-background-light);
  cursor: not-allowed;
}

select.form-control {
  cursor: pointer;
}

textarea.form-control {
  resize: vertical;
  min-height: 100px;
}

.char-count {
  text-align: right;
  font-size: var(--font-size-xs);
  color: var(--color-text-muted);
  margin-top: 4px;
}

/* 訊息 */
.error-message,
.success-message {
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  margin-top: 16px;
  font-size: var(--font-size-sm);
}

.error-message {
  background: #ffebee;
  color: #c62828;
  border-left: 3px solid #c62828;
}

.success-message {
  background: #e8f5e9;
  color: #2e7d32;
  border-left: 3px solid #2e7d32;
}

/* Modal 底部 */
.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-3);
  padding: var(--space-4) var(--space-6) var(--space-6);
  border-top: 1px solid var(--color-border-light);
}

.btn {
  padding: var(--space-3) var(--space-6);
  border: none;
  border-radius: var(--radius-sm);
  font-size: var(--font-size-sm);
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
  min-height: var(--touch-target-min);
}

.btn:focus-visible {
  outline: 3px solid var(--color-primary-600);
  outline-offset: 2px;
}

.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-cancel {
  background: var(--color-background-light);
  color: var(--color-text-muted);
}

.btn-cancel:hover:not(:disabled) {
  background: var(--color-border);
}

.btn-report {
  background: var(--color-like);
  color: white;
}

.btn-report:hover:not(:disabled) {
  background: var(--color-like-hover);
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(255, 107, 107, 0.3);
}

/* 動畫 */
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.3s ease;
}

.modal-enter-active .modal-content,
.modal-leave-active .modal-content {
  transition: transform 0.3s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-from .modal-content,
.modal-leave-to .modal-content {
  transform: scale(0.9);
}

/* 響應式設計 */
@media (max-width: 768px) {
  .modal-content {
    max-height: 95vh;
  }

  .modal-header h2 {
    font-size: var(--font-size-xl);
  }

  .modal-body {
    padding: 20px 16px;
  }

  .modal-footer {
    padding: 12px 16px 20px;
    flex-direction: column;
  }

  .btn {
    width: 100%;
  }
}
</style>
