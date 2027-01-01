<!--
  Home.vue
  未登入訪客的介紹頁。已登入者由路由守衛直接導向探索頁（管理員導向管理後台）。
-->
<template>
  <div class="home">
    <header class="home-header">
      <BrandLogo />
      <router-link to="/login" class="text-link login-link">登入</router-link>
    </header>

    <main class="hero">
      <div class="hero-text">
        <h1>從共同興趣<wbr />開始認識一個人</h1>
        <p class="lead">
          先看你們都喜歡什麼、對方怎麼介紹自己，再決定要不要喜歡。不趕時間，一次認識一個人。
        </p>
        <div class="hero-actions">
          <AnimatedButton @click="$router.push('/register')">註冊帳號</AnimatedButton>
          <AnimatedButton variant="secondary" @click="$router.push('/login')">
            我有帳號了
          </AnimatedButton>
        </div>
      </div>

      <!-- 產品示意：用真正的檔案元件呈現，內容為虛構範例 -->
      <div class="preview" aria-hidden="true" inert>
        <div class="preview-card"><ProfileContent :user="SAMPLE_USER" /></div>
      </div>
    </main>

    <ul class="features">
      <li v-for="feature in FEATURES" :key="feature.title">
        <Icon :name="feature.icon" size="md" decorative class="feature-icon" />
        <div>
          <h2>{{ feature.title }}</h2>
          <p>{{ feature.text }}</p>
        </div>
      </li>
    </ul>
  </div>
</template>

<script setup>
import ProfileContent from '@/components/ProfileContent.vue'
import AnimatedButton from '@/components/ui/AnimatedButton.vue'
import BrandLogo from '@/components/ui/BrandLogo.vue'
import Icon from '@/components/ui/Icon.vue'

const SAMPLE_USER = {
  display_name: '小晴',
  age: 28,
  distance_km: 2.4,
  bio: '週末喜歡往山裡跑，平日靠咖啡續命。想找個能一起慢慢散步聊天的人。',
  interests: ['登山', '咖啡', '攝影', '閱讀'],
  common_interests: ['登山', '咖啡'],
  photos: []
}

const FEATURES = [
  {
    icon: 'people',
    title: '看得懂的配對理由',
    text: '依共同興趣、距離與活躍度推薦，並標出你們都喜歡的事。'
  },
  {
    icon: 'chatbubbles',
    title: '互相喜歡才能聊天',
    text: '雙方都按下喜歡才會開啟對話，不會收到陌生訊息。'
  },
  {
    icon: 'shield-check',
    title: '安心使用',
    text: '照片審核、封鎖與舉報，加上信任分數限制違規帳號。'
  }
]
</script>

<style scoped>
.home {
  display: flex;
  flex-direction: column;
  min-height: 100dvh;
  max-width: var(--page-wide);
  margin: 0 auto;
  padding: var(--space-4) var(--space-5) var(--space-10);
}

.home-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.login-link {
  display: inline-flex;
  align-items: center;
  min-height: var(--touch-target-min);
}

.hero {
  flex: 1;
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 0.9fr);
  align-items: center;
  gap: var(--space-12);
  padding: var(--space-8) 0;
}

.hero-text h1 {
  font-size: clamp(2.25rem, 5vw, 3.5rem);
  font-weight: var(--font-weight-extrabold);
  line-height: 1.15;
  letter-spacing: -0.02em;
  word-break: keep-all;
}

.lead {
  max-width: 34ch;
  margin-top: var(--space-5);
  font-size: var(--font-size-lg);
  line-height: var(--line-height-relaxed);
  color: var(--color-text-secondary);
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  margin-top: var(--space-8);
}

.preview-card {
  max-width: 380px;
  margin: 0 auto;
  background: var(--color-surface);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-card-hover);
  overflow: hidden;
}

.preview-card :deep(.hero-photo) {
  height: 200px;
  background: linear-gradient(135deg, #fecdd3, #fed7aa);
}

.features {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-6);
  padding-top: var(--space-8);
  border-top: 1px solid var(--color-primary-200);
  list-style: none;
}

.features li {
  display: flex;
  gap: var(--space-3);
}

.feature-icon {
  flex-shrink: 0;
  align-self: flex-start;
  color: var(--color-primary-600);
}

.features h2 {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-bold);
}

.features p {
  margin-top: var(--space-1);
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
}

@media (max-width: 768px) {
  .hero {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--space-8);
  }

  .features {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--space-5);
  }
}
</style>
