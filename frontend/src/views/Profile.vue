<template>
  <div class="page">
    <PageHeader :title="pageTitle">
      <template v-if="profileStore.hasProfile && !isCreating && !isEditing" #actions>
        <AnimatedButton variant="secondary" size="sm" @click="startEditing">
          <Icon name="edit" size="sm" decorative /> 編輯
        </AnimatedButton>
      </template>
    </PageHeader>

    <!-- 載入中 -->
    <HeartLoader v-if="profileStore.loading && !profileStore.profile" text="載入個人檔案..." />

    <!-- 尚未建立檔案 -->
    <div v-else-if="!profileStore.hasProfile && !isCreating" class="card">
      <EmptyState
        icon="person"
        title="先介紹一下你自己"
        message="建立個人檔案後，就能開始認識新朋友"
      >
        <AnimatedButton @click="startCreating">建立個人檔案</AnimatedButton>
      </EmptyState>
    </div>

    <!-- 建立/編輯檔案表單 -->
    <div v-else-if="isCreating || isEditing">
      <div class="card">
        <!-- 步驟指示器 -->
        <div class="steps" role="list" aria-label="建立檔案步驟">
          <div
            class="step"
            role="listitem"
            :class="{ active: currentStep === 1, completed: currentStep > 1 }"
            :aria-current="currentStep === 1 ? 'step' : undefined"
          >
            <div class="step-number" aria-hidden="true">1</div>
            <div class="step-label">基本資料</div>
          </div>
          <div
            class="step"
            role="listitem"
            :class="{ active: currentStep === 2, completed: currentStep > 2 }"
            :aria-current="currentStep === 2 ? 'step' : undefined"
          >
            <div class="step-number" aria-hidden="true">2</div>
            <div class="step-label">上傳照片</div>
          </div>
          <div
            class="step"
            role="listitem"
            :class="{ active: currentStep === 3 }"
            :aria-current="currentStep === 3 ? 'step' : undefined"
          >
            <div class="step-number" aria-hidden="true">3</div>
            <div class="step-label">興趣標籤</div>
          </div>
        </div>

        <!-- 步驟 1: 基本資料 -->
        <div v-show="currentStep === 1" class="step-content">
          <div class="field">
            <label for="display_name" class="field-label">顯示名稱 *</label>
            <input
              id="display_name"
              v-model="formData.display_name"
              type="text"
              class="control"
              maxlength="100"
              placeholder="輸入你的名字或暱稱"
              required
            />
          </div>

          <div class="field">
            <label for="gender" class="field-label">性別 *</label>
            <select id="gender" v-model="formData.gender" class="control" required>
              <option value="">請選擇</option>
              <option value="male">男性</option>
              <option value="female">女性</option>
              <option value="non_binary">非二元性別</option>
              <option value="prefer_not_to_say">不願透露</option>
            </select>
          </div>

          <div class="field">
            <label for="bio" class="field-label">個人簡介 *</label>
            <textarea
              id="bio"
              v-model="formData.bio"
              class="control"
              maxlength="500"
              rows="4"
              placeholder="介紹一下自己吧..."
              required
            ></textarea>
            <small class="field-hint field-hint--end">{{ formData.bio?.length || 0 }} / 500</small>
          </div>

          <div class="field">
            <label for="location_name" class="field-label">地點 *</label>

            <!-- 自動定位按鈕 -->
            <AnimatedButton
              variant="secondary"
              block
              class="locate-btn"
              :loading="gettingLocation"
              loading-text="定位中，請稍候"
              @click="getAutoLocation"
            >
              <Icon name="location" size="sm" decorative /> 自動獲取我的位置
            </AnimatedButton>

            <!-- 城市選擇下拉選單 -->
            <select id="location_name" v-model="formData.location_name" class="control">
              <option value="">或手動選擇城市</option>
              <optgroup label="北部">
                <option value="台北市">台北市</option>
                <option value="新北市">新北市</option>
                <option value="基隆市">基隆市</option>
                <option value="桃園市">桃園市</option>
                <option value="新竹市">新竹市</option>
                <option value="新竹縣">新竹縣</option>
              </optgroup>
              <optgroup label="中部">
                <option value="苗栗縣">苗栗縣</option>
                <option value="台中市">台中市</option>
                <option value="彰化縣">彰化縣</option>
                <option value="南投縣">南投縣</option>
                <option value="雲林縣">雲林縣</option>
              </optgroup>
              <optgroup label="南部">
                <option value="嘉義市">嘉義市</option>
                <option value="嘉義縣">嘉義縣</option>
                <option value="台南市">台南市</option>
                <option value="高雄市">高雄市</option>
                <option value="屏東縣">屏東縣</option>
              </optgroup>
              <optgroup label="東部">
                <option value="宜蘭縣">宜蘭縣</option>
                <option value="花蓮縣">花蓮縣</option>
                <option value="台東縣">台東縣</option>
              </optgroup>
              <optgroup label="離島">
                <option value="澎湖縣">澎湖縣</option>
                <option value="金門縣">金門縣</option>
                <option value="連江縣">連江縣（馬祖）</option>
              </optgroup>
            </select>

            <!-- 顯示座標信息（GPS 定位成功時） -->
            <InlineAlert v-if="formData.gps_location" tone="success" class="locate-result">
              GPS 定位成功（已模糊化保護隱私）
            </InlineAlert>
          </div>

          <div class="form-actions">
            <AnimatedButton variant="secondary" @click="cancelEdit"> 取消 </AnimatedButton>
            <AnimatedButton variant="primary" @click="nextStep"> 下一步 </AnimatedButton>
          </div>
        </div>

        <!-- 步驟 2: 上傳照片 -->
        <div v-show="currentStep === 2" class="step-content">
          <PhotoUploader @photos-changed="fetchProfileData" />

          <div class="form-actions">
            <AnimatedButton variant="secondary" @click="currentStep = 1"> 上一步 </AnimatedButton>
            <AnimatedButton variant="primary" @click="nextStep"> 下一步 </AnimatedButton>
          </div>
        </div>

        <!-- 步驟 3: 興趣標籤 -->
        <div v-show="currentStep === 3" class="step-content">
          <InterestSelector v-model="selectedInterests" />

          <div class="form-actions">
            <AnimatedButton variant="secondary" @click="currentStep = 2"> 上一步 </AnimatedButton>
            <AnimatedButton
              :disabled="profileStore.loading"
              :loading="profileStore.loading"
              @click="submitProfile"
            >
              完成
            </AnimatedButton>
          </div>
        </div>

        <!-- 錯誤訊息 -->
        <InlineAlert v-if="profileStore.error" tone="error" class="form-alert">
          {{ profileStore.error }}
        </InlineAlert>
      </div>
    </div>

    <!-- 顯示檔案 -->
    <template v-else>
      <div class="card">
        <!-- 檔案頭部 -->
        <div class="profile-header">
          <img
            v-if="profileStore.profilePicture"
            class="avatar"
            :src="profileStore.profilePicture"
            :alt="profileStore.profile.display_name"
          />
          <div v-else class="avatar avatar-placeholder" aria-hidden="true">
            {{ (profileStore.profile.display_name || 'U')[0].toUpperCase() }}
          </div>
          <div class="profile-info">
            <h2 class="profile-name">
              {{ profileStore.profile.display_name }}
              <span v-if="profileStore.profile.age" class="profile-age">{{
                profileStore.profile.age
              }}</span>
            </h2>
            <p v-if="profileStore.profile.location_name" class="profile-location">
              <Icon name="location" size="xs" decorative />
              {{ profileStore.profile.location_name }}
            </p>
            <!-- 檔案狀態 -->
            <div class="status-badges">
              <Badge :variant="profileStore.isProfileComplete ? 'success' : 'warning'">
                {{ profileStore.isProfileComplete ? '檔案完整' : '檔案不完整' }}
              </Badge>
              <Badge :variant="profileStore.profile.is_visible ? 'success' : 'default'">
                {{ profileStore.profile.is_visible ? '公開中' : '已隱藏' }}
              </Badge>
            </div>
          </div>
        </div>
      </div>

      <!-- 個人簡介 -->
      <section class="card">
        <h2 class="section-title">關於我</h2>
        <p class="bio">{{ profileStore.profile.bio }}</p>
      </section>

      <!-- 照片（駁回照片已下架，不在此顯示） -->
      <section
        v-if="profileStore.visiblePhotos.length > 0 || profileStore.rejectedPhotosCount > 0"
        class="card"
      >
        <h2 class="section-title">照片（{{ profileStore.visiblePhotos.length }}/6）</h2>
        <div v-if="profileStore.visiblePhotos.length > 0" class="photo-grid">
          <div v-for="photo in profileStore.visiblePhotos" :key="photo.id" class="photo-item">
            <img :src="photo.url" :alt="`照片 ${photo.display_order}`" />
            <Badge v-if="photo.is_profile_picture" variant="primary" class="photo-badge">
              主頭像
            </Badge>
            <!-- 巡邏制：PENDING 照片已公開上架，角標僅提示審核進行中 -->
            <Badge
              v-if="photo.moderation_status === 'PENDING'"
              variant="warning"
              class="photo-badge photo-badge--bottom"
            >
              審核中
            </Badge>
          </div>
        </div>
        <InlineAlert
          v-if="profileStore.rejectedPhotosCount > 0"
          tone="warning"
          class="rejected-notice"
        >
          有 {{ profileStore.rejectedPhotosCount }} 張照片未通過審核，
          <button type="button" class="notice-link" @click="goToPhotoStep">
            前往編輯查看原因或提出申訴
          </button>
        </InlineAlert>
      </section>

      <!-- 興趣標籤 -->
      <section v-if="profileStore.profileInterests.length > 0" class="card">
        <h2 class="section-title">興趣（{{ profileStore.profileInterests.length }}）</h2>
        <InterestTags :tags="interestTags" />
      </section>

      <!-- 配對偏好 -->
      <section class="card">
        <h2 class="section-title">配對偏好</h2>
        <dl class="preferences">
          <div>
            <dt>年齡範圍</dt>
            <dd>
              {{ profileStore.profile.min_age_preference }}–{{
                profileStore.profile.max_age_preference
              }}
              歲
            </dd>
          </div>
          <div>
            <dt>距離</dt>
            <dd>{{ profileStore.profile.max_distance_km }} 公里內</dd>
          </div>
          <div>
            <dt>想認識的對象</dt>
            <dd>{{ getGenderPreferenceText(profileStore.profile.gender_preference) }}</dd>
          </div>
        </dl>
        <router-link to="/settings" class="text-link">調整配對偏好</router-link>
      </section>
    </template>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useProfileStore } from '@/stores/profile'
import { useUserStore } from '@/stores/user'
import PhotoUploader from '@/components/PhotoUploader.vue'
import InterestSelector from '@/components/InterestSelector.vue'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import Badge from '@/components/ui/Badge.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import HeartLoader from '@/components/ui/HeartLoader.vue'
import Icon from '@/components/ui/Icon.vue'
import InlineAlert from '@/components/ui/InlineAlert.vue'
import InterestTags from '@/components/ui/InterestTags.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { useFormDirty } from '@/composables/useFormDirty'
import { useMessage, useDialog } from 'naive-ui'
import { logger } from '@/utils/logger'

const router = useRouter()
const profileStore = useProfileStore()
const userStore = useUserStore()
const message = useMessage()
const dialog = useDialog()

// 表單狀態
const isCreating = ref(false)
const isEditing = ref(false)
const currentStep = ref(1)
const gettingLocation = ref(false)

// 表單資料
const formData = ref({
  display_name: '',
  gender: '',
  bio: '',
  location_name: '',
  gps_location: null // 存儲 GPS 定位結果 { latitude, longitude }
})

// 原始表單資料（用於髒狀態檢測）
const originalFormData = ref({
  display_name: '',
  gender: '',
  bio: '',
  location_name: '',
  gps_location: null
})

// 選擇的興趣標籤
const selectedInterests = ref([])

const pageTitle = computed(() => {
  if (isCreating.value) return '建立個人檔案'
  if (isEditing.value) return '編輯個人檔案'
  return '個人檔案'
})

const interestTags = computed(() =>
  profileStore.profileInterests.map((interest) => ({
    name: interest.name,
    common: false
  }))
)

// 表單髒狀態追蹤（僅在編輯模式下啟用）
const { isDirty, setClean } = useFormDirty(formData, originalFormData, {
  confirmMessage: '您的個人檔案有未儲存的變更，確定要離開嗎？',
  // 只有在編輯/建立模式下才啟用確認
  confirmOnLeave: true
})

/**
 * 開始建立檔案
 */
const startCreating = () => {
  isCreating.value = true
  currentStep.value = 1
  resetFormData()
}

/**
 * 開始編輯檔案
 */
const startEditing = () => {
  isEditing.value = true
  currentStep.value = 1
  // 填充現有資料
  const existingData = {
    display_name: profileStore.profile.display_name,
    gender: profileStore.profile.gender,
    bio: profileStore.profile.bio,
    location_name: profileStore.profile.location_name || '',
    gps_location: null
  }
  formData.value = { ...existingData }
  // 儲存原始資料用於髒狀態檢測
  originalFormData.value = { ...existingData }
  selectedInterests.value = profileStore.profileInterests.map((i) => i.id)
}

/**
 * 從檢視模式直接前往照片編輯步驟（處理未通過審核的照片）
 */
const goToPhotoStep = () => {
  startEditing()
  currentStep.value = 2
}

/**
 * 取消編輯
 */
const cancelEdit = () => {
  isCreating.value = false
  isEditing.value = false
  currentStep.value = 1
  resetFormData()
}

/**
 * 重置表單資料
 */
const resetFormData = () => {
  formData.value = {
    display_name: '',
    gender: '',
    bio: '',
    location_name: ''
  }
  selectedInterests.value = []
}

/**
 * 下一步
 */
const nextStep = async () => {
  // 驗證步驟 1
  if (currentStep.value === 1) {
    if (!formData.value.display_name || !formData.value.gender || !formData.value.bio) {
      message.warning('請填寫所有必填欄位')
      return
    }
    // 如果是建立模式，先儲存基本資料
    if (isCreating.value) {
      await saveBasicInfo()
      // 如果建立失敗，不繼續下一步
      if (!profileStore.profile) {
        return
      }
      // 建立成功後直接進入下一步
      currentStep.value++
      return
    }
    // 編輯模式：有改動就在這一步存檔，名稱或自介沒通過審核時當場就看得到，
    // 不必等到第三步按「完成」才被退回
    if (isEditing.value && isDirty.value) {
      if (!(await saveBasicChanges())) {
        return
      }
      message.success('基本資料已儲存')
    }
  }

  // 驗證步驟 2（可選提示）
  if (currentStep.value === 2) {
    if (profileStore.profilePhotos.length === 0) {
      // 使用 Promise 包裝 dialog 調用
      return new Promise((resolve) => {
        dialog.warning({
          title: '提醒',
          content: '建議至少上傳 1 張照片以提高配對成功率，確定要跳過嗎？',
          positiveText: '繼續',
          negativeText: '返回',
          onPositiveClick: () => {
            currentStep.value++
            resolve()
          }
        })
      })
    }
  }

  // 驗證步驟 3
  if (currentStep.value === 3) {
    if (selectedInterests.value.length < 3 || selectedInterests.value.length > 10) {
      message.warning('請選擇 3-10 個興趣標籤')
      return
    }
  }

  // 只有在步驟 2 沒有返回 Promise 時才前進到下一步
  if (currentStep.value !== 2 || profileStore.profilePhotos.length > 0) {
    currentStep.value++
  }
}

/**
 * 位置模糊化（保護隱私）
 * 添加 500m-1km 隨機偏移，避免洩漏精確位置
 */
const fuzzyLocation = (latitude, longitude) => {
  // 添加 0.005 度隨機偏移（約 500m-1km）
  const offset = 0.005
  const randomLat = latitude + (Math.random() - 0.5) * offset
  const randomLng = longitude + (Math.random() - 0.5) * offset

  // 保留 4 位小數（約 10m 精度）
  return {
    latitude: Math.round(randomLat * 10000) / 10000,
    longitude: Math.round(randomLng * 10000) / 10000
  }
}

/**
 * 自動獲取用戶位置（使用瀏覽器 Geolocation API）
 */
const getAutoLocation = async () => {
  if (!navigator.geolocation) {
    message.warning('您的瀏覽器不支援定位功能，請手動選擇城市')
    return
  }

  gettingLocation.value = true

  try {
    const position = await new Promise((resolve, reject) => {
      navigator.geolocation.getCurrentPosition(resolve, reject, {
        enableHighAccuracy: true, // 高精度定位
        timeout: 10000, // 10 秒超時
        maximumAge: 0 // 不使用快取位置
      })
    })

    const { latitude, longitude } = position.coords

    // 位置模糊化保護隱私
    const fuzzyCoords = fuzzyLocation(latitude, longitude)

    // 存儲 GPS 座標
    formData.value.gps_location = fuzzyCoords

    // 反向地理編碼（簡化版：根據座標判斷大概城市）
    const cityName = getCityFromCoords(latitude, longitude)
    if (cityName) {
      formData.value.location_name = cityName
    }

    message.success('定位成功！已自動獲取您的位置')
    logger.log('GPS location obtained:', fuzzyCoords)
  } catch (error) {
    logger.error('定位失敗:', error)

    // 根據錯誤類型顯示不同訊息
    if (error.code === 1) {
      message.warning('您拒絕了定位權限，請手動選擇城市')
    } else if (error.code === 2) {
      message.error('無法獲取位置，請檢查 GPS 或網路連接')
    } else if (error.code === 3) {
      message.warning('定位超時，請手動選擇城市')
    } else {
      message.warning('定位失敗，請手動選擇城市')
    }
  } finally {
    gettingLocation.value = false
  }
}

/**
 * 根據座標判斷城市（簡化版反向地理編碼）
 */
const getCityFromCoords = (lat, lng) => {
  // 台灣主要城市的大概範圍（簡化判斷）
  const cityRanges = [
    { name: '台北市', lat: [24.95, 25.25], lng: [121.45, 121.65] },
    { name: '新北市', lat: [24.8, 25.3], lng: [121.3, 122.0] },
    { name: '基隆市', lat: [25.08, 25.18], lng: [121.68, 121.8] },
    { name: '桃園市', lat: [24.8, 25.1], lng: [120.9, 121.5] },
    { name: '新竹市', lat: [24.75, 24.85], lng: [120.9, 121.0] },
    { name: '台中市', lat: [24.0, 24.3], lng: [120.5, 120.9] },
    { name: '台南市', lat: [22.9, 23.1], lng: [120.1, 120.35] },
    { name: '高雄市', lat: [22.5, 22.8], lng: [120.2, 120.45] }
  ]

  for (const city of cityRanges) {
    if (lat >= city.lat[0] && lat <= city.lat[1] && lng >= city.lng[0] && lng <= city.lng[1]) {
      return city.name
    }
  }

  return '台灣' // 預設值
}

/**
 * 將地點名稱轉換為經緯度（擴展版）
 */
const geocodeLocation = (locationName) => {
  // 輸入驗證
  if (!locationName || typeof locationName !== 'string') {
    logger.warn('地點名稱無效')
    return null
  }

  // 長度限制
  if (locationName.length > 50) {
    logger.warn('地點名稱過長')
    return null
  }

  // 只允許中文、英文、數字和常見符號
  const validPattern = /^[\u4e00-\u9fa5a-zA-Z0-9\s-]+$/
  if (!validPattern.test(locationName)) {
    logger.warn('地點名稱包含無效字符')
    return null
  }

  // 台灣所有縣市的經緯度（城市中心點座標）
  const cityCoordinates = {
    // 北部
    台北市: { latitude: 25.033, longitude: 121.5654 },
    新北市: { latitude: 25.012, longitude: 121.4659 },
    基隆市: { latitude: 25.1276, longitude: 121.7392 },
    桃園市: { latitude: 24.9936, longitude: 121.301 },
    新竹市: { latitude: 24.8138, longitude: 120.9675 },
    新竹縣: { latitude: 24.8387, longitude: 121.0177 },
    // 中部
    苗栗縣: { latitude: 24.5602, longitude: 120.8214 },
    台中市: { latitude: 24.1477, longitude: 120.6736 },
    彰化縣: { latitude: 24.0518, longitude: 120.5161 },
    南投縣: { latitude: 23.9609, longitude: 120.9719 },
    雲林縣: { latitude: 23.7092, longitude: 120.4313 },
    // 南部
    嘉義市: { latitude: 23.48, longitude: 120.4491 },
    嘉義縣: { latitude: 23.4518, longitude: 120.2554 },
    台南市: { latitude: 22.9997, longitude: 120.227 },
    高雄市: { latitude: 22.6273, longitude: 120.3014 },
    屏東縣: { latitude: 22.5519, longitude: 120.5487 },
    // 東部
    宜蘭縣: { latitude: 24.7021, longitude: 121.7378 },
    花蓮縣: { latitude: 23.9871, longitude: 121.6015 },
    台東縣: { latitude: 22.7583, longitude: 121.1444 },
    // 離島
    澎湖縣: { latitude: 23.5712, longitude: 119.5793 },
    金門縣: { latitude: 24.4324, longitude: 118.317 },
    連江縣: { latitude: 26.1605, longitude: 119.9515 } // 馬祖
  }

  // 直接匹配完整地點名稱
  const coords = cityCoordinates[locationName]

  if (!coords) {
    logger.warn(`未找到城市座標: ${locationName}`)
    return null
  }

  return coords
}

/**
 * 將 formData 中的位置欄位（gps_location / location_name）
 * 轉換為 API 所需的 location 物件，並清理臨時欄位。
 * @returns 處理後的 profileData，若地點無法識別則回傳 null
 */
const resolveLocationData = (profileData) => {
  // 優先使用 GPS 定位座標（更精確）
  if (profileData.gps_location) {
    profileData.location = {
      latitude: profileData.gps_location.latitude,
      longitude: profileData.gps_location.longitude,
      location_name: profileData.location_name || '台灣'
    }
    delete profileData.gps_location
    delete profileData.location_name
  }
  // 降級：使用城市中心座標
  else if (profileData.location_name) {
    const coords = geocodeLocation(profileData.location_name)
    if (!coords) {
      return null
    }
    profileData.location = {
      latitude: coords.latitude,
      longitude: coords.longitude,
      location_name: profileData.location_name
    }
    delete profileData.location_name
  }
  return profileData
}

/**
 * 儲存基本資料
 */
const saveBasicInfo = async () => {
  try {
    const profileData = resolveLocationData({ ...formData.value })
    if (!profileData) {
      message.error('無法識別該地點，請選擇有效的城市')
      return
    }

    await profileStore.createProfile(profileData)
    // 只有成功後才切換狀態
    isCreating.value = false
    isEditing.value = true
    setClean() // 標記表單為乾淨狀態
    message.success('個人檔案創建成功')
  } catch (error) {
    logger.error('建立個人檔案失敗:', error)
    message.error(profileStore.error || '創建失敗，請檢查網絡連接')
    // 不改變狀態，讓用戶可以重試
  }
}

/**
 * 儲存編輯中的基本資料
 * @returns {Promise<boolean>} 是否儲存成功
 */
const saveBasicChanges = async () => {
  let profileData = { ...formData.value }
  const locationChanged =
    profileData.gps_location != null ||
    profileData.location_name !== originalFormData.value?.location_name

  if (locationChanged) {
    profileData = resolveLocationData(profileData)
    if (!profileData) {
      message.error('無法識別該地點，請選擇有效的城市')
      return false
    }
  } else {
    // 位置沒動就不要送：否則會用「縣市中心座標」蓋掉原本的 GPS 定位
    // （只改自我介紹，距離配對卻跟著失真），八都以外用 GPS 建檔的人也會存不了
    delete profileData.gps_location
    delete profileData.location_name
  }

  try {
    await profileStore.updateProfile(profileData)
  } catch (error) {
    logger.error('儲存基本資料失敗:', error)
    message.error(profileStore.error || '儲存失敗，請稍後再試')
    return false
  }

  // 以剛存好的內容作為新的比對基準（GPS 座標已送出，不再重複送）
  formData.value = { ...formData.value, gps_location: null }
  originalFormData.value = { ...formData.value }
  return true
}

/**
 * 提交完整檔案
 */
const submitProfile = async () => {
  try {
    // 基本資料通常已在第一步存好；這裡只處理仍有未儲存改動的情況
    if (isEditing.value && isDirty.value && !(await saveBasicChanges())) {
      currentStep.value = 1
      return
    }

    // 更新興趣標籤
    if (selectedInterests.value.length >= 3 && selectedInterests.value.length <= 10) {
      await profileStore.updateInterests(selectedInterests.value)
    }

    // 完成
    isCreating.value = false
    isEditing.value = false
    currentStep.value = 1
    setClean() // 標記表單為乾淨狀態

    // 重新載入檔案
    await fetchProfileData()
  } catch (error) {
    logger.error('儲存檔案失敗:', error)
    message.error(profileStore.error || '儲存失敗，請稍後再試')
  }
}

/**
 * 取得檔案資料
 */
const fetchProfileData = async () => {
  try {
    await profileStore.fetchProfile()
  } catch (error) {
    logger.error('取得檔案失敗:', error)
  }
}

/**
 * 取得性別偏好文字
 */
const getGenderPreferenceText = (preference) => {
  const map = {
    male: '男性',
    female: '女性',
    both: '男女皆可',
    all: '不限'
  }
  return map[preference] || '未設定'
}

// 初始化
onMounted(async () => {
  // 檢查登入狀態
  if (!userStore.isAuthenticated) {
    router.push('/login')
    return
  }

  // 取得檔案
  await fetchProfileData()

  // 取得興趣標籤
  await profileStore.fetchInterestTags()
})
</script>

<style scoped>
/* 步驟指示器 */
.steps {
  display: flex;
  justify-content: space-between;
  position: relative;
  margin-bottom: var(--space-8);
}

.steps::before {
  content: '';
  position: absolute;
  top: 19px;
  left: 16.6%;
  right: 16.6%;
  height: 2px;
  background: var(--color-border);
}

.step {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  flex: 1;
  gap: var(--space-2);
}

.step-number {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border: 2px solid var(--color-border);
  border-radius: var(--radius-full);
  background: var(--color-surface);
  color: var(--color-text-muted);
  font-weight: var(--font-weight-bold);
}

.step-label {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-muted);
}

.step.completed .step-number {
  border-color: var(--color-primary-600);
  color: var(--color-primary-700);
}

.step.active .step-number {
  border-color: var(--color-primary-600);
  background: var(--color-primary-600);
  color: #fff;
}

.step.active .step-label {
  color: var(--color-primary-700);
}

.locate-btn {
  margin-bottom: var(--space-3);
}

.locate-result,
.form-alert,
.rejected-notice {
  margin-top: var(--space-4);
}

/* 檔案顯示 */
.profile-header {
  display: flex;
  align-items: center;
  gap: var(--space-5);
}

.avatar {
  flex-shrink: 0;
  width: 104px;
  height: 104px;
  border-radius: var(--radius-full);
  object-fit: cover;
}

.avatar-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-primary-gradient);
  color: #fff;
  font-size: 2.5rem;
  font-weight: var(--font-weight-bold);
}

.profile-info {
  min-width: 0;
}

.profile-name {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-extrabold);
  overflow-wrap: anywhere;
}

.profile-age {
  font-weight: var(--font-weight-normal);
  color: var(--color-text-muted);
}

.profile-location {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  color: var(--color-text-muted);
}

.status-badges {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-top: var(--space-3);
}

.bio {
  color: var(--color-text-secondary);
  line-height: var(--line-height-relaxed);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

/* 照片網格 */
.photo-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3);
}

.photo-item {
  position: relative;
  aspect-ratio: 1;
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--color-primary-100);
}

.photo-item img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.photo-badge {
  position: absolute;
  top: var(--space-2);
  left: var(--space-2);
}

.photo-badge--bottom {
  top: auto;
  bottom: var(--space-2);
}

.notice-link {
  border: none;
  background: none;
  font-weight: var(--font-weight-semibold);
  text-decoration: underline;
  cursor: pointer;
}

/* 偏好設定 */
.preferences {
  margin-bottom: var(--space-4);
}

.preferences > div {
  display: flex;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-3) 0;
  border-bottom: 1px solid var(--color-border-light);
}

.preferences dt {
  color: var(--color-text-muted);
}

.preferences dd {
  font-weight: var(--font-weight-semibold);
}

@media (max-width: 480px) {
  .avatar {
    width: 80px;
    height: 80px;
  }

  .photo-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
