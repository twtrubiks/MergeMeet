<!--
  AuthLayout.vue
  登入前頁面的版面 - 登入、註冊、忘記密碼、重置密碼、Email 驗證、管理員登入共用

  使用方式:
  <AuthLayout title="歡迎回來" subtitle="登入 MergeMeet 開始配對">
    表單
    <template #footer>還沒有帳號？...</template>
  </AuthLayout>
-->
<template>
  <div class="auth-page">
    <div class="auth-card">
      <router-link to="/" class="brand">
        <BrandLogo />
      </router-link>

      <div class="auth-header">
        <h1>{{ title }}</h1>
        <p v-if="subtitle">{{ subtitle }}</p>
        <slot name="subtitle"></slot>
      </div>

      <slot></slot>

      <div v-if="$slots.footer" class="auth-footer">
        <slot name="footer"></slot>
      </div>
    </div>
  </div>
</template>

<script setup>
import BrandLogo from '@/components/ui/BrandLogo.vue'

defineProps({
  title: {
    type: String,
    required: true
  },
  subtitle: {
    type: String,
    default: ''
  }
})
</script>

<style scoped>
.auth-page {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100dvh;
  padding: var(--space-6) var(--space-4);
}

/* 已登入但尚未驗證 Email 時上方有導覽列 */
.with-navbar .auth-page {
  min-height: calc(100dvh - var(--navbar-height));
}

.auth-card {
  width: 100%;
  max-width: 440px;
  padding: var(--space-10);
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-card);
}

.brand {
  display: inline-block;
  margin-bottom: var(--space-6);
  text-decoration: none;
}

.auth-header {
  margin-bottom: var(--space-6);
}

.auth-header h1 {
  font-size: 1.75rem;
  font-weight: var(--font-weight-extrabold);
  line-height: var(--line-height-tight);
}

.auth-header p {
  margin-top: var(--space-2);
  color: var(--color-text-muted);
}

.auth-footer {
  margin-top: var(--space-6);
  padding-top: var(--space-5);
  border-top: 1px solid var(--color-border-light);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

@media (max-width: 480px) {
  .auth-card {
    padding: var(--space-6) var(--space-5);
  }
}
</style>
