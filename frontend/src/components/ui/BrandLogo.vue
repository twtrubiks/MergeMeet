<!--
  BrandLogo.vue
  品牌標誌 - 雙心交疊加上字標
-->
<template>
  <span class="brand-logo">
    <svg class="mark" viewBox="0 0 40 28" aria-hidden="true">
      <path
        class="heart back"
        d="M27 25 C19 18.5 15.5 15 15.5 10 A6 6 0 0 1 27 7.2 A6 6 0 0 1 38.5 10 C38.5 15 35 18.5 27 25Z"
      />
      <path
        class="heart front"
        d="M13 25 C5 18.5 1.5 15 1.5 10 A6 6 0 0 1 13 7.2 A6 6 0 0 1 24.5 10 C24.5 15 21 18.5 13 25Z"
      />
    </svg>
    <span class="wordmark">MergeMeet</span>
  </span>
</template>

<style scoped>
.brand-logo {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
}

.mark {
  width: 34px;
  height: 24px;
}

.heart.back {
  fill: var(--color-like);
}

.heart.front {
  fill: var(--color-primary-600);
  fill-opacity: 0.88;
}

.wordmark {
  color: var(--color-primary-700);
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-extrabold);
  letter-spacing: -0.02em;
}
</style>
