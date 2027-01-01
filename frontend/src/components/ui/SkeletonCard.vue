<!--
  SkeletonCard.vue
  人物卡片骨架 - 配對列表與誰喜歡我載入中使用，版面對應 PersonCard
-->
<template>
  <div class="skeleton-card" role="status" aria-label="載入中">
    <div class="row">
      <div class="block avatar"></div>
      <div class="lines">
        <div class="block line name"></div>
        <div class="block line meta"></div>
      </div>
    </div>
    <div class="row tags">
      <div v-for="i in 3" :key="i" class="block tag"></div>
    </div>
    <div class="block button"></div>
  </div>
</template>

<style scoped>
.skeleton-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
}

.row {
  display: flex;
  align-items: center;
  gap: var(--space-4);
}

.row.tags {
  gap: var(--space-2);
}

.lines {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.block {
  background: var(--color-primary-100);
  border-radius: var(--radius-sm);
  animation: skeleton-pulse 1.4s ease-in-out infinite;
}

.avatar {
  width: 72px;
  height: 72px;
  border-radius: var(--radius-full);
}

.name {
  width: 45%;
  height: 22px;
}

.meta {
  width: 65%;
  height: 16px;
}

.tag {
  width: 64px;
  height: 26px;
  border-radius: var(--radius-full);
}

.button {
  width: 120px;
  height: 44px;
  border-radius: var(--radius-md);
}

@keyframes skeleton-pulse {
  50% {
    opacity: 0.45;
  }
}
</style>
