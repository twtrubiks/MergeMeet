<template>
  <n-config-provider :theme-overrides="themeOverrides" :locale="zhTW" :date-locale="dateZhTW">
    <n-message-provider>
      <n-dialog-provider>
        <n-notification-provider>
          <div id="app">
            <!-- 全域導航欄（已登入時顯示） -->
            <NavBar />

            <!-- 主要內容區域 -->
            <main :class="{ 'with-navbar': userStore.isAuthenticated }">
              <RouterView />
            </main>
          </div>
        </n-notification-provider>
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup>
import { onMounted, watch } from 'vue'
import { RouterView } from 'vue-router'
import {
  NConfigProvider,
  NMessageProvider,
  NDialogProvider,
  NNotificationProvider,
  zhTW,
  dateZhTW
} from 'naive-ui'
import { themeOverrides } from '@/assets/theme'
import { useUserStore } from '@/stores/user'
import { useWebSocketStore } from '@/stores/websocket'
import { useNotificationStore } from '@/stores/notification'
import { useChatStore } from '@/stores/chat'
import { useProfileStore } from '@/stores/profile'
import { useDiscoveryStore } from '@/stores/discovery'
import { useSafetyStore } from '@/stores/safety'
import NavBar from '@/components/layout/NavBar.vue'

const userStore = useUserStore()
const wsStore = useWebSocketStore()
const notificationStore = useNotificationStore()
const chatStore = useChatStore()
const profileStore = useProfileStore()
const discoveryStore = useDiscoveryStore()
const safetyStore = useSafetyStore()

// 初始化：從 token 恢復用戶資料
onMounted(() => {
  userStore.initializeFromToken()

  // 初始化通知監聽器（註冊三種通知類型的處理器）
  notificationStore.initNotificationListeners()

  // 初始化聊天訊息處理器
  chatStore.initChatHandlers()

  // 啟動全域 WebSocket 自動連接監聽
  wsStore.initAutoConnect()
})

// 統一處理登入/登出狀態變化（包含頁面刷新時的初始載入）
watch(
  () => [userStore.isAuthenticated, !!userStore.user?.email_verified || !!userStore.user?.is_admin],
  async ([isAuth, canUseApp]) => {
    if (isAuth) {
      // Email 尚未驗證時後端會拒絕這些請求（403），等驗證完成後這個 watch 會再跑一次
      if (!canUseApp) return

      // 用戶登入時，並行載入 profile 和通知
      await Promise.all([
        profileStore.fetchProfile().catch(() => {
          // Profile 不存在是正常情況（新用戶）
        }),
        notificationStore.fetchNotifications().catch((err) => {
          console.error('Failed to fetch notifications:', err)
        })
      ])
    } else {
      // 用戶登出時，重置狀態
      // 每個存有用戶資料的 Store 都要清：同一瀏覽器換帳號登入時，
      // 殘留的配對、喜歡我的人、封鎖名單、可收回的卡片會被下一位用戶看到或操作到
      profileStore.$reset()
      notificationStore.$reset()
      chatStore.$reset()
      discoveryStore.$reset()
      safetyStore.$reset()
    }
  },
  { immediate: true } // 頁面載入時立即執行，處理刷新情況
)
</script>

<style>
#app {
  min-height: 100dvh;
}

/* 有導航欄時，主要內容區域需要留出頂部空間 */
main.with-navbar {
  padding-top: var(--navbar-height);
}
</style>
