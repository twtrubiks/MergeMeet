<!--
  SkeletonListItem.vue
  列表列骨架 - 訊息與通知載入中使用，版面對應 base.css 的 .list-row
-->
<template>
  <div class="list-row skeleton-row" role="status" aria-label="載入中">
    <div class="block avatar"></div>
    <div class="lines">
      <div class="block line name"></div>
      <div class="block line message"></div>
    </div>
  </div>
</template>

<style scoped>
.skeleton-row {
  cursor: default;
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
  flex-shrink: 0;
  width: 48px;
  height: 48px;
  border-radius: var(--radius-full);
}

.name {
  width: 35%;
  height: 18px;
}

.message {
  width: 75%;
  height: 14px;
}

@keyframes skeleton-pulse {
  50% {
    opacity: 0.45;
  }
}
</style>
