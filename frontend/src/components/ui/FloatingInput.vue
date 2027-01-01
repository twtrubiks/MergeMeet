<template>
  <div
    class="floating-input"
    :class="{
      'has-value': hasValue,
      'is-focused': isFocused,
      'has-error': error,
      'has-toggle': showPasswordToggle && type === 'password'
    }"
  >
    <input
      :id="id"
      :type="computedType"
      :value="modelValue"
      :placeholder="placeholder"
      :required="required"
      :disabled="disabled"
      :autocomplete="autocomplete"
      :aria-invalid="!!error"
      :aria-describedby="error ? `${id}-error` : undefined"
      class="input-field"
      @input="$emit('update:modelValue', $event.target.value)"
      @focus="isFocused = true"
      @blur="isFocused = false"
    />
    <label :for="id" class="input-label">
      {{ label }}
    </label>
    <button
      v-if="showPasswordToggle && type === 'password'"
      type="button"
      class="password-toggle"
      :aria-label="showPassword ? '隱藏密碼' : '顯示密碼'"
      @click="togglePasswordVisibility"
    >
      <Icon :name="showPassword ? 'eye-off' : 'eye'" size="sm" decorative />
    </button>
    <div v-if="error" :id="`${id}-error`" class="error-message" role="alert" aria-live="assertive">
      {{ error }}
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import Icon from '@/components/ui/Icon.vue'

const props = defineProps({
  id: {
    type: String,
    required: true
  },
  label: {
    type: String,
    required: true
  },
  type: {
    type: String,
    default: 'text'
  },
  modelValue: {
    type: [String, Number],
    default: ''
  },
  placeholder: {
    type: String,
    default: ''
  },
  required: {
    type: Boolean,
    default: false
  },
  disabled: {
    type: Boolean,
    default: false
  },
  autocomplete: {
    type: String,
    default: 'off'
  },
  error: {
    type: String,
    default: ''
  },
  showPasswordToggle: {
    type: Boolean,
    default: false
  }
})

defineEmits(['update:modelValue'])

const isFocused = ref(false)
const showPassword = ref(false)

const hasValue = computed(() => props.modelValue !== '' && props.modelValue !== null)

// 計算實際的 input type（用於密碼顯示切換）
const computedType = computed(() => {
  if (props.type === 'password' && props.showPasswordToggle && showPassword.value) {
    return 'text'
  }
  return props.type
})

// 切換密碼顯示
const togglePasswordVisibility = () => {
  showPassword.value = !showPassword.value
}
</script>

<style scoped>
.floating-input {
  position: relative;
  margin-bottom: var(--space-6);
}

.input-field {
  width: 100%;
  height: 52px;
  padding: 0 var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  font-size: var(--font-size-base);
  background: var(--color-surface);
  outline: none;
  transition:
    border-color var(--duration-normal),
    box-shadow var(--duration-normal);
}

.input-field:hover:not(:disabled) {
  border-color: var(--color-primary-300);
}

.input-field:focus {
  border-color: var(--color-primary-600);
  box-shadow: 0 0 0 3px var(--color-primary-alpha-20);
}

.input-field:disabled {
  background-color: var(--color-surface-muted);
  cursor: not-allowed;
}

/* 以輸入框高度定位，不受下方錯誤訊息影響 */
.input-label {
  position: absolute;
  left: 12px;
  top: 26px;
  transform: translateY(-50%);
  padding: 0 4px;
  border-radius: 4px;
  background: var(--color-surface);
  color: var(--color-text-muted);
  pointer-events: none;
  transition:
    top var(--duration-normal) var(--easing-default),
    font-size var(--duration-normal) var(--easing-default);
}

.floating-input.has-value .input-label,
.floating-input.is-focused .input-label {
  top: 0;
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
}

.floating-input.is-focused .input-label {
  color: var(--color-primary-700);
}

.floating-input.has-error .input-field {
  border-color: var(--color-danger);
}

.floating-input.has-error .input-label,
.error-message {
  color: var(--color-danger);
}

.error-message {
  margin-top: var(--space-2);
  font-size: var(--font-size-sm);
}

.floating-input.has-toggle .input-field {
  padding-right: 52px;
}

.password-toggle {
  position: absolute;
  right: 4px;
  top: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  width: var(--touch-target-min);
  height: var(--touch-target-min);
  border: none;
  border-radius: var(--radius-full);
  background: none;
  color: var(--color-text-muted);
  cursor: pointer;
}

.password-toggle:hover {
  color: var(--color-primary-700);
}
</style>
