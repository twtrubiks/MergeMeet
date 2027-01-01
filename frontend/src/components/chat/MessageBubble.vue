<template>
  <div :class="['message-bubble', isOwn ? 'message-own' : 'message-other']">
    <!-- 對方頭像 (只在對方訊息顯示) -->
    <div v-if="!isOwn && showAvatar" class="message-avatar">
      <n-avatar
        :src="otherUserAvatar"
        :fallback-src="defaultAvatar"
        size="small"
        round
        object-fit="cover"
      />
    </div>

    <!-- 訊息內容 -->
    <div class="message-content-wrapper">
      <!-- 文字訊息（自己的訊息可以右鍵刪除） -->
      <template v-if="isTextMessage">
        <n-dropdown
          v-if="isOwn"
          trigger="manual"
          :show="showDropdown"
          :options="dropdownOptions"
          @select="handleDropdownSelect"
          @clickoutside="showDropdown = false"
        >
          <div class="message-content" @contextmenu.prevent="handleContextMenu">
            {{ message.content }}
          </div>
        </n-dropdown>

        <!-- 對方的訊息（不可刪除） -->
        <div v-else class="message-content">{{ message.content }}</div>
      </template>

      <!-- 圖片/GIF 訊息 -->
      <template v-else-if="isImageMessage">
        <n-dropdown
          v-if="isOwn"
          trigger="manual"
          :show="showDropdown"
          :options="dropdownOptions"
          @select="handleDropdownSelect"
          @clickoutside="showDropdown = false"
        >
          <div
            class="message-image"
            @click="handleImageClick"
            @contextmenu.prevent="handleContextMenu"
          >
            <img :src="imageContent.thumbnail_url" :alt="isGif ? 'GIF' : '圖片'" loading="lazy" />
            <div v-if="isGif" class="gif-badge">GIF</div>
          </div>
        </n-dropdown>

        <!-- 對方的圖片（不可刪除） -->
        <div v-else class="message-image" @click="handleImageClick">
          <img :src="imageContent.thumbnail_url" :alt="isGif ? 'GIF' : '圖片'" loading="lazy" />
          <div v-if="isGif" class="gif-badge">GIF</div>
        </div>
      </template>

      <!-- 訊息資訊 (時間、已讀狀態) -->
      <div class="message-info">
        <span class="message-time">{{ formattedTime }}</span>
        <span v-if="isOwn && message.is_read" class="message-status"> ✓✓ 已讀 </span>
        <span v-else-if="isOwn" class="message-status"> ✓ 已送達 </span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, h } from 'vue'
import { NAvatar, NDropdown, NIcon } from 'naive-ui'
import { TrashOutline } from '@vicons/ionicons5'

const props = defineProps({
  message: {
    type: Object,
    required: true
  },
  isOwn: {
    type: Boolean,
    default: false
  },
  showAvatar: {
    type: Boolean,
    default: true
  },
  otherUserAvatar: {
    type: String,
    default: null
  }
})

const emit = defineEmits(['delete', 'preview-image'])

const defaultAvatar = '/default-avatar.svg'
const showDropdown = ref(false)

// 判斷訊息類型
const isTextMessage = computed(() => {
  return !props.message.message_type || props.message.message_type === 'TEXT'
})

const isImageMessage = computed(() => {
  return ['IMAGE', 'GIF'].includes(props.message.message_type)
})

const isGif = computed(() => {
  return props.message.message_type === 'GIF'
})

// 只顯示本站上傳的圖片：外部網址放進 <img src> 會讓瀏覽器自動向對方的伺服器
// 發出請求（洩漏 IP 與裝置資訊）。後端也會驗證，這裡是第二道防線
const BROKEN_IMAGE = '/default-avatar.svg'
const safeImageUrl = (url) =>
  typeof url === 'string' && url.startsWith('/uploads/') && !url.includes('..') ? url : BROKEN_IMAGE

// 解析圖片內容
const imageContent = computed(() => {
  if (!isImageMessage.value) return null
  let parsed
  try {
    parsed = JSON.parse(props.message.content)
  } catch {
    // 如果解析失敗，假設 content 本身就是 URL
    parsed = {
      image_url: props.message.content,
      thumbnail_url: props.message.content
    }
  }
  return {
    ...parsed,
    image_url: safeImageUrl(parsed?.image_url),
    thumbnail_url: safeImageUrl(parsed?.thumbnail_url)
  }
})

// 右鍵選單選項
const dropdownOptions = [
  {
    label: '刪除訊息',
    key: 'delete',
    icon: () => h(NIcon, null, { default: () => h(TrashOutline) })
  }
]

// 處理右鍵點擊
const handleContextMenu = (e) => {
  e.preventDefault()
  showDropdown.value = true
}

// 處理選單選擇
const handleDropdownSelect = (key) => {
  if (key === 'delete') {
    emit('delete', props.message.id)
  }
  showDropdown.value = false
}

// 處理圖片點擊（放大查看）
const handleImageClick = () => {
  if (imageContent.value) {
    emit('preview-image', imageContent.value.image_url)
  }
}

// 格式化時間
const formattedTime = computed(() => {
  if (!props.message.sent_at) return ''

  const date = new Date(props.message.sent_at)
  const now = new Date()
  const diffMs = now - date
  const diffMins = Math.floor(diffMs / 60000)
  const diffHours = Math.floor(diffMs / 3600000)
  const diffDays = Math.floor(diffMs / 86400000)

  if (diffMins < 1) return '剛剛'
  if (diffMins < 60) return `${diffMins} 分鐘前`
  if (diffHours < 24) return `${diffHours} 小時前`
  if (diffDays < 7) return `${diffDays} 天前`

  return date.toLocaleDateString('zh-TW', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
})
</script>

<style scoped>
.message-bubble {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  margin-bottom: var(--space-4);
}

.message-own {
  flex-direction: row-reverse;
}

.message-avatar {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
}

.message-content-wrapper {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--space-1);
  max-width: 75%;
}

.message-own .message-content-wrapper {
  align-items: flex-end;
}

.message-content {
  padding: 10px 16px;
  border-radius: 20px;
  background: var(--color-primary-50);
  color: var(--color-text-primary);
  line-height: var(--line-height-normal);
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.message-other .message-content {
  border-top-left-radius: 6px;
}

.message-own .message-content {
  border-top-right-radius: 6px;
  background: var(--color-primary-600);
  color: #fff;
}

/* 圖片訊息樣式 */
.message-image {
  position: relative;
  max-width: 250px;
  border-radius: var(--radius-lg);
  overflow: hidden;
  cursor: pointer;
}

.message-image img {
  display: block;
  width: 100%;
  background-color: var(--color-surface-muted);
}

.gif-badge {
  position: absolute;
  bottom: 8px;
  left: 8px;
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(45, 34, 38, 0.7);
  color: #fff;
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
}

.message-info {
  display: flex;
  gap: var(--space-2);
  padding: 0 var(--space-1);
  font-size: var(--font-size-xs);
  color: var(--color-text-muted);
  white-space: nowrap;
}
</style>
