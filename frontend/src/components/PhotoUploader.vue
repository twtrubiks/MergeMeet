<template>
  <div class="photo-uploader">
    <h2 class="section-title">照片（{{ profileStore.profilePhotos.length }}/6）</h2>
    <p class="hint">最多上傳 6 張。拖曳可調整順序，點星號設為主頭像。</p>

    <!-- 照片網格 -->
    <div ref="gridRef" class="photo-grid">
      <div
        v-for="photo in localPhotos"
        :key="photo.id"
        class="photo-card"
        :class="{
          'photo-pending': photo.moderation_status === 'PENDING',
          'photo-rejected': photo.moderation_status === 'REJECTED'
        }"
      >
        <!-- 駁回照片的實體檔案已下架，不載入避免破圖（卡片底色 + 遮罩仍完整呈現狀態） -->
        <img
          v-if="photo.moderation_status !== 'REJECTED'"
          :src="photo.url"
          :alt="`照片 ${photo.display_order}`"
        />
        <!-- 駁回卡片的操作集中在 rejected-mask（設主頭像後端會拒絕，拖拽也已停用） -->
        <div v-if="photo.moderation_status !== 'REJECTED'" class="photo-overlay">
          <button
            class="btn-delete"
            title="刪除"
            aria-label="刪除此照片"
            @click="handleDelete(photo.id)"
          >
            <Icon name="trash" size="sm" decorative />
          </button>
          <!-- 審核中的照片不提供手動設主頭像（後端允許，但 UI 引導用戶等審核通過） -->
          <button
            v-if="!photo.is_profile_picture && photo.moderation_status !== 'PENDING'"
            class="btn-set-primary"
            title="設為主頭像"
            aria-label="將此照片設為主頭像"
            @click="handleSetPrimary(photo.id)"
          >
            <Icon name="star" size="sm" decorative />
          </button>
          <div v-if="photo.is_profile_picture" class="photo-badge">主頭像</div>
        </div>
        <!-- 待審核遮罩 -->
        <div v-if="photo.moderation_status === 'PENDING'" class="pending-mask">
          <span>審核中</span>
        </div>
        <!-- 被拒絕提示 -->
        <div v-if="photo.moderation_status === 'REJECTED'" class="rejected-mask">
          <span>未通過</span>
          <small v-if="photo.rejection_reason">{{ photo.rejection_reason }}</small>
          <div class="rejected-actions">
            <span v-if="appealStatusByUrl[photo.url]" class="appeal-status">
              {{ appealStatusByUrl[photo.url] === 'REJECTED' ? '申訴未通過' : '申訴審核中' }}
            </span>
            <button v-else class="appeal-btn" @click.stop="openAppealModal(photo)">提出申訴</button>
            <button
              class="rejected-delete-btn"
              aria-label="刪除此照片"
              @click.stop="handleDelete(photo.id)"
            >
              刪除照片
            </button>
          </div>
        </div>
        <!-- 拖拽提示 -->
        <div v-if="photo.moderation_status !== 'REJECTED'" class="drag-hint">⋮⋮</div>
      </div>

      <!-- 上傳格：排在照片後面，不是 .photo-card 所以不會被拖曳 -->
      <button
        v-if="localPhotos.length < 6"
        type="button"
        class="upload-card"
        :disabled="uploading"
        @click="triggerFileInput"
      >
        <Icon :name="uploading ? 'hourglass' : 'camera'" size="md" decorative />
        {{ uploading ? '上傳中...' : '新增照片' }}
      </button>
    </div>
    <input
      ref="fileInput"
      type="file"
      accept="image/*"
      aria-label="選擇要上傳的照片"
      style="display: none"
      @change="handleFileSelect"
    />

    <!-- 錯誤訊息 -->
    <InlineAlert v-if="error" tone="error" class="form-alert">{{ error }}</InlineAlert>

    <!-- 申訴 Modal -->
    <BaseModal :show="showAppealModal" title="照片申訴" @close="closeAppealModal">
      <!-- 拒絕原因（駁回照片的實體檔案已下架，不顯示預覽） -->
      <InlineAlert tone="error" class="appeal-block">
        <strong>照片已下架</strong>
        <div>拒絕原因：{{ appealingPhoto?.rejection_reason || '未說明' }}</div>
      </InlineAlert>

      <!-- 申訴結果說明 -->
      <InlineAlert tone="info" class="appeal-block">
        申訴通過後照片將自動恢復上架，並退還被扣除的信任分數；每張照片僅能申訴一次。
      </InlineAlert>

      <!-- 申訴理由 -->
      <label for="appeal-reason" class="field-label">申訴理由</label>
      <textarea
        id="appeal-reason"
        v-model="appealReason"
        class="control"
        placeholder="請詳細說明為什麼您認為這張照片應該通過審核（至少 20 字）"
        maxlength="1000"
        rows="4"
      ></textarea>
      <small class="field-hint field-hint--end">
        <template v-if="appealReason.length < 20">
          至少需要 20 字，還差 {{ 20 - appealReason.length }} 字
        </template>
        <template v-else>{{ appealReason.length }} / 1000</template>
      </small>

      <template #footer>
        <AnimatedButton variant="secondary" @click="closeAppealModal">取消</AnimatedButton>
        <AnimatedButton
          :disabled="appealReason.length < 20"
          :loading="appealLoading"
          @click="submitAppeal"
        >
          提交申訴
        </AnimatedButton>
      </template>
    </BaseModal>
  </div>
</template>

<script setup>
import { apiErrorMessage } from '@/utils/apiError'
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import Sortable from 'sortablejs'
import { useProfileStore } from '@/stores/profile'
import apiClient from '@/api/client'
import { logger } from '@/utils/logger'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import Icon from '@/components/ui/Icon.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'

const emit = defineEmits(['photos-changed'])

const profileStore = useProfileStore()
const fileInput = ref(null)
const uploading = ref(false)
const error = ref(null)
const reordering = ref(false)

// 本地照片順序狀態（用於拖拽）
const localPhotos = ref([])

// 同步 store 照片到本地（以陣列長度和 ID 順序作為淺層比較依據）
watch(
  () => profileStore.profilePhotos.map((p) => p.id).join(','),
  () => {
    localPhotos.value = [...profileStore.profilePhotos]
  },
  { immediate: true }
)

// 已申訴過的照片（url → 申訴狀態）。每張照片只能申訴一次，申訴過就不再顯示申訴按鈕
const appealStatusByUrl = ref({})

const loadPhotoAppeals = async () => {
  try {
    const response = await apiClient.get('/moderation/appeals/my', { params: { page_size: 100 } })
    const statuses = {}
    for (const appeal of response.data.appeals) {
      if (appeal.appeal_type === 'PHOTO') {
        statuses[appeal.rejected_content] = appeal.status
      }
    }
    appealStatusByUrl.value = statuses
  } catch (err) {
    // 查不到就維持顯示申訴按鈕，重複申訴後端仍會擋下
    logger.error('[PhotoUploader] Load appeals failed:', err)
  }
}

// 有被駁回的照片時才需要查申訴記錄
watch(
  () =>
    profileStore.profilePhotos
      .filter((p) => p.moderation_status === 'REJECTED')
      .map((p) => p.url)
      .join(','),
  (rejectedUrls) => {
    if (rejectedUrls) loadPhotoAppeals()
  },
  { immediate: true }
)

// 申訴相關狀態
const showAppealModal = ref(false)
const appealingPhoto = ref(null)
const appealReason = ref('')
const appealLoading = ref(false)

/**
 * 觸發檔案選擇
 */
const triggerFileInput = () => {
  if (!uploading.value) {
    fileInput.value?.click()
  }
}

/**
 * 處理檔案選擇
 */
const handleFileSelect = async (event) => {
  const file = event.target.files?.[0]
  if (!file) return

  // 驗證檔案類型
  if (!file.type.startsWith('image/')) {
    error.value = '只能上傳圖片檔案'
    return
  }

  // 驗證檔案大小 (5MB，與後端 MAX_UPLOAD_SIZE 一致)
  if (file.size > 5 * 1024 * 1024) {
    error.value = '圖片大小不能超過 5MB'
    return
  }

  // 上傳
  uploading.value = true
  error.value = null

  try {
    await profileStore.uploadPhoto(file)
    emit('photos-changed')
    // 清除檔案輸入
    if (fileInput.value) {
      fileInput.value.value = ''
    }
  } catch (err) {
    error.value = apiErrorMessage(err, '上傳失敗')
  } finally {
    uploading.value = false
  }
}

// SortableJS 直接搬動 DOM，但畫面應由 localPhotos 決定：
// 放開時先把節點放回原位，再更新陣列，交給 Vue 重新排列
const gridRef = ref(null)
let sortable = null
let nextSiblingBeforeDrag = null

const handleSortEnd = ({ item, from, oldIndex, newIndex }) => {
  from.insertBefore(item, nextSiblingBeforeDrag)
  nextSiblingBeforeDrag = null
  if (oldIndex === newIndex) return

  const next = [...localPhotos.value]
  const [moved] = next.splice(oldIndex, 1)
  next.splice(newIndex, 0, moved)
  localPhotos.value = next
  handleDragEnd()
}

onMounted(() => {
  sortable = Sortable.create(gridRef.value, {
    animation: 200,
    draggable: '.photo-card',
    ghostClass: 'photo-ghost',
    dragClass: 'photo-dragging',
    filter: '.photo-rejected',
    onStart: ({ item }) => {
      nextSiblingBeforeDrag = item.nextSibling
    },
    onEnd: handleSortEnd
  })
})

onBeforeUnmount(() => {
  sortable?.destroy()
  sortable = null
})

// 儲存順序期間暫停拖曳，避免連續拖曳造成順序互相覆蓋
watch(reordering, (busy) => sortable?.option('disabled', busy))

/**
 * 處理拖拽結束
 */
const handleDragEnd = async () => {
  // 檢查順序是否有變化
  const currentOrder = profileStore.profilePhotos.map((p) => p.id)
  const newOrder = localPhotos.value.map((p) => p.id)

  // 如果順序相同，不需要更新
  if (JSON.stringify(currentOrder) === JSON.stringify(newOrder)) {
    return
  }

  reordering.value = true
  error.value = null

  try {
    await profileStore.reorderPhotos(newOrder)
    emit('photos-changed')
    logger.debug('[PhotoUploader] Photos reordered successfully')
  } catch (err) {
    // 失敗時恢復原順序
    localPhotos.value = [...profileStore.profilePhotos]
    error.value = apiErrorMessage(err, '調整順序失敗')
    logger.error('[PhotoUploader] Reorder failed:', err)
  } finally {
    reordering.value = false
  }
}

/**
 * 處理刪除照片
 */
const handleDelete = async (photoId) => {
  if (!confirm('確定要刪除這張照片嗎？')) {
    return
  }

  error.value = null

  try {
    await profileStore.deletePhoto(photoId)
    emit('photos-changed')
  } catch (err) {
    error.value = apiErrorMessage(err, '刪除失敗')
  }
}

/**
 * 處理設定主頭像
 */
const handleSetPrimary = async (photoId) => {
  error.value = null

  try {
    await profileStore.setProfilePicture(photoId)
    emit('photos-changed')
    logger.debug('[PhotoUploader] Profile picture set successfully')
  } catch (err) {
    error.value = apiErrorMessage(err, '設定主頭像失敗')
    logger.error('[PhotoUploader] Set profile picture failed:', err)
  }
}

/**
 * 開啟申訴 Modal
 */
const openAppealModal = (photo) => {
  appealingPhoto.value = photo
  appealReason.value = ''
  showAppealModal.value = true
}

/**
 * 關閉申訴 Modal
 */
const closeAppealModal = () => {
  showAppealModal.value = false
  appealingPhoto.value = null
  appealReason.value = ''
}

/**
 * 提交申訴
 */
const submitAppeal = async () => {
  if (appealReason.value.length < 20) {
    error.value = '申訴理由至少需要 20 字'
    return
  }

  appealLoading.value = true
  error.value = null

  try {
    await apiClient.post('/moderation/appeals', {
      appeal_type: 'PHOTO',
      rejected_content: appealingPhoto.value.url,
      violations: appealingPhoto.value.rejection_reason || '未說明',
      reason: appealReason.value
    })

    appealStatusByUrl.value = { ...appealStatusByUrl.value, [appealingPhoto.value.url]: 'PENDING' }
    logger.debug('[PhotoUploader] Appeal submitted successfully')
    alert('申訴已提交，請等待審核')
    closeAppealModal()
  } catch (err) {
    logger.error('[PhotoUploader] Appeal failed:', err)
    // 422 驗證錯誤的 detail 是陣列，直接顯示會變成 [object Object]
    const detail = err.response?.data?.detail
    const msg = typeof detail === 'string' ? detail : '申訴提交失敗'
    error.value = msg
    alert(msg)
    // 可能是在別的裝置申訴過了：重新查一次，讓卡片顯示正確狀態
    loadPhotoAppeals()
  } finally {
    appealLoading.value = false
  }
}
</script>

<style scoped>
.hint {
  margin-bottom: var(--space-4);
  color: var(--color-text-muted);
}

.photo-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3);
}

.photo-card {
  position: relative;
  aspect-ratio: 1;
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--color-surface-muted);
  cursor: grab;
  user-select: none;
}

.photo-card:active {
  cursor: grabbing;
}

.photo-card img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

/* 拖拽時的幽靈效果（class 由 SortableJS 加上） */
.photo-ghost {
  opacity: 0.5;
  border: 2px dashed var(--color-primary-500);
}

/* 正在拖拽的元素 */
.photo-dragging {
  box-shadow: var(--shadow-card-hover);
}

.photo-badge,
.drag-hint,
.pending-mask span,
.rejected-mask span,
.rejected-mask small {
  padding: 3px 10px;
  border-radius: var(--radius-full);
  background: rgba(45, 34, 38, 0.78);
  color: #fff;
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
}

.photo-badge {
  position: absolute;
  top: var(--space-2);
  right: var(--space-2);
  background: var(--color-primary-600);
}

.drag-hint {
  position: absolute;
  top: var(--space-2);
  left: var(--space-2);
  opacity: 0;
  transition: opacity var(--duration-normal);
  pointer-events: none;
}

.photo-card:hover .drag-hint {
  opacity: 1;
}

.photo-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  transition: background-color var(--duration-slow);
}

.photo-card:hover .photo-overlay {
  background: rgba(45, 34, 38, 0.45);
}

.btn-delete,
.btn-set-primary {
  display: flex;
  align-items: center;
  justify-content: center;
  width: var(--touch-target-min);
  height: var(--touch-target-min);
  border: none;
  border-radius: var(--radius-full);
  background: var(--color-surface);
  cursor: pointer;
  opacity: 0;
  transition: opacity var(--duration-slow);
}

.btn-delete {
  color: var(--color-danger);
}

.btn-set-primary {
  color: var(--color-warning-dot);
}

.photo-card:hover .btn-delete,
.photo-card:hover .btn-set-primary,
.photo-card:focus-within .btn-delete,
.photo-card:focus-within .btn-set-primary {
  opacity: 1;
}

/* 觸控裝置沒有 hover：按鈕常駐顯示，移到角落避免蓋住審核狀態
   （設主頭像放右上角，與「主頭像」標籤互斥不會重疊） */
@media (hover: none) {
  .btn-delete,
  .btn-set-primary {
    position: absolute;
    top: var(--space-2);
    opacity: 1;
    box-shadow: var(--shadow-card);
  }

  .btn-delete {
    left: var(--space-2);
  }

  .btn-set-primary {
    right: var(--space-2);
  }

  .drag-hint {
    display: none;
  }
}

/* 上傳區域 */
.upload-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  aspect-ratio: 1;
  border: 2px dashed var(--color-primary-300);
  border-radius: var(--radius-md);
  background: var(--color-primary-50);
  color: var(--color-primary-700);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
}

.upload-card:hover:not(:disabled) {
  border-color: var(--color-primary-600);
}

.upload-card:disabled {
  cursor: wait;
}

/* 審核狀態 */
.pending-mask,
.rejected-mask {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-1);
  padding: var(--space-2);
  pointer-events: none;
}

.pending-mask span {
  background: var(--color-warning);
}

.photo-rejected {
  border: 2px solid var(--color-danger-border);
  background: var(--color-danger-soft);
}

.rejected-mask {
  justify-content: center;
}

.rejected-mask span {
  background: var(--color-danger);
}

.rejected-mask small {
  background: none;
  color: var(--color-danger);
  text-align: center;
  overflow-wrap: anywhere;
}

.rejected-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: var(--space-1);
}

.appeal-btn,
.rejected-delete-btn {
  min-height: 32px;
  padding: 0 var(--space-3);
  border: 1px solid var(--color-danger-border);
  border-radius: var(--radius-full);
  background: var(--color-surface);
  color: var(--color-danger);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
  pointer-events: auto;
}

.appeal-btn:hover,
.rejected-delete-btn:hover {
  border-color: var(--color-danger);
}

.rejected-mask .appeal-status {
  background: var(--color-surface);
  color: var(--color-text-secondary);
}

.form-alert {
  margin-top: var(--space-4);
}

.appeal-block {
  margin-bottom: var(--space-4);
}

@media (max-width: 560px) {
  .photo-grid,
  .upload-section {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
