<!--
  NavBar.vue
  全域導航欄 - 頁面頂部 Header

  功能：
  - 顯示應用 Logo/標題
  - 整合 NotificationBell 通知鈴鐺組件
  - 提供導航連結
-->
<template>
  <header v-if="userStore.isAuthenticated" class="navbar">
    <div class="navbar-content">
      <!-- 左側：Logo/標題 -->
      <div class="navbar-left">
        <router-link to="/" class="logo-link" aria-label="MergeMeet 首頁">
          <BrandLogo />
        </router-link>
      </div>

      <!-- 中間：導航連結 -->
      <nav class="navbar-center">
        <router-link to="/discovery" class="nav-link" active-class="active">
          <Icon name="search" size="sm" decorative />
          <span class="nav-text">探索</span>
        </router-link>
        <router-link to="/likes-you" class="nav-link" active-class="active">
          <Icon name="heart-half" size="sm" decorative />
          <span class="nav-text">誰喜歡我</span>
        </router-link>
        <router-link to="/matches" class="nav-link" active-class="active">
          <Icon name="heart" size="sm" decorative />
          <span class="nav-text">配對</span>
        </router-link>
        <router-link to="/messages" class="nav-link" active-class="active">
          <Icon name="chat" size="sm" decorative />
          <span class="nav-text">訊息</span>
        </router-link>
      </nav>

      <!-- 右側：通知鈴鐺 + 用戶選單 -->
      <div class="navbar-right">
        <!-- 通知鈴鐺 -->
        <NotificationBell />

        <!-- 用戶選單 -->
        <n-dropdown :options="userMenuOptions" @select="handleUserMenuSelect">
          <n-button text class="user-menu-btn" aria-label="使用者選單">
            <n-avatar v-if="userAvatar" :src="userAvatar" :size="32" round object-fit="cover" />
            <n-avatar v-else :size="32" round>
              {{ userInitial }}
            </n-avatar>
          </n-button>
        </n-dropdown>
      </div>
    </div>
  </header>
</template>

<script setup>
import { computed, h } from 'vue'
import { useRouter } from 'vue-router'
import { NIcon, NDropdown, NButton, NAvatar } from 'naive-ui'
import { PersonOutline, SettingsOutline, LogOutOutline, ShieldOutline } from '@vicons/ionicons5'
import { useUserStore } from '@/stores/user'
import { useProfileStore } from '@/stores/profile'
import NotificationBell from '@/components/NotificationBell.vue'
import BrandLogo from '@/components/ui/BrandLogo.vue'
import Icon from '@/components/ui/Icon.vue'

const router = useRouter()
const userStore = useUserStore()
const profileStore = useProfileStore()

/**
 * 用戶頭像（優先用正方形縮圖節省流量，無縮圖時退回原圖）
 */
const userAvatar = computed(() => {
  const profile = profileStore.profile
  if (profile?.photos?.length > 0) {
    const primaryPhoto = profile.photos.find((p) => p.is_profile_picture) || profile.photos[0]
    return primaryPhoto?.thumbnail_url || primaryPhoto?.url || null
  }
  return null
})

/**
 * 用戶名稱首字母（無頭像時顯示）
 */
const userInitial = computed(() => {
  const name = profileStore.profile?.display_name || userStore.user?.email || ''
  return name.charAt(0).toUpperCase()
})

/**
 * 渲染圖示
 */
const renderIcon = (icon) => {
  return () => h(NIcon, null, { default: () => h(icon) })
}

/**
 * 用戶選單選項（根據用戶角色動態生成）
 */
const userMenuOptions = computed(() => {
  const options = [
    {
      label: '個人檔案',
      key: 'profile',
      icon: renderIcon(PersonOutline)
    },
    {
      label: '設定',
      key: 'settings',
      icon: renderIcon(SettingsOutline)
    }
  ]

  // 管理員用戶顯示管理後台入口
  if (userStore.isAdmin) {
    options.push({
      type: 'divider',
      key: 'd1'
    })
    options.push({
      label: '管理後台',
      key: 'admin',
      icon: renderIcon(ShieldOutline)
    })
  }

  options.push({
    type: 'divider',
    key: 'd2'
  })
  options.push({
    label: '登出',
    key: 'logout',
    icon: renderIcon(LogOutOutline)
  })

  return options
})

/**
 * 處理用戶選單選擇
 */
const handleUserMenuSelect = async (key) => {
  switch (key) {
    case 'profile':
      router.push('/profile')
      break
    case 'settings':
      router.push('/settings')
      break
    case 'admin':
      router.push('/admin')
      break
    case 'logout':
      // 等登出完成再跳轉：token 還沒清掉時路由守衛會把人導回原頁
      await userStore.logout()
      router.push('/login')
      break
  }
}
</script>

<style scoped>
.navbar {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: var(--navbar-height);
  background-color: var(--color-surface);
  border-bottom: 1px solid var(--color-border-light);
  z-index: var(--z-fixed);
}

.navbar-content {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  max-width: var(--page-wide);
  height: 100%;
  margin: 0 auto;
  padding: 0 var(--space-4);
}

.logo-link {
  display: flex;
  align-items: center;
  min-height: var(--touch-target-min);
  text-decoration: none;
}

.navbar-center {
  display: flex;
  gap: var(--space-1);
}

.nav-link {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  min-width: var(--touch-target-min);
  min-height: var(--touch-target-min);
  padding: 0 var(--space-4);
  border-radius: var(--radius-full);
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  text-decoration: none;
  transition:
    background-color var(--duration-normal),
    color var(--duration-normal);
}

.nav-link:hover {
  color: var(--color-primary-700);
}

.nav-link.active {
  background-color: var(--color-primary-alpha-10);
  color: var(--color-primary-700);
}

.navbar-right {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.user-menu-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: var(--touch-target-min);
  min-height: var(--touch-target-min);
}

@media (max-width: 768px) {
  /* 只在視覺上隱藏文字，螢幕閱讀器仍讀得到連結名稱 */
  .nav-text {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }

  .nav-link {
    padding: 0;
  }
}

/* 窄螢幕只留標誌圖形，把空間讓給導覽 */
@media (max-width: 480px) {
  .navbar-content {
    padding: 0 var(--space-3);
  }

  .logo-link :deep(.wordmark) {
    display: none;
  }

  .navbar-right {
    gap: 0;
  }
}
</style>
