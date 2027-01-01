<!--
  PasswordRules.vue
  密碼規則檢查清單 - 重置密碼與修改密碼共用

  strength: { length, uppercase, lowercase, number }（皆為 boolean）
-->
<template>
  <ul class="password-rules">
    <li v-for="rule in RULES" :key="rule.key" :class="{ valid: strength[rule.key] }">
      <Icon :name="strength[rule.key] ? 'check-circle' : 'close-circle'" size="xs" decorative />
      {{ rule.text }}
      <span class="sr-only">{{ strength[rule.key] ? '（已符合）' : '（未符合）' }}</span>
    </li>
  </ul>
</template>

<script setup>
import Icon from './Icon.vue'

const RULES = [
  { key: 'length', text: '至少 8 個字元' },
  { key: 'uppercase', text: '包含大寫字母' },
  { key: 'lowercase', text: '包含小寫字母' },
  { key: 'number', text: '包含數字' }
]

defineProps({
  strength: {
    type: Object,
    required: true
  }
})
</script>

<style scoped>
.password-rules {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: var(--space-2);
  margin: calc(-1 * var(--space-3)) 0 var(--space-6);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
  list-style: none;
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
}

.password-rules li {
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

.password-rules li.valid {
  color: var(--color-success);
}
</style>
