/**
 * useFormDirty 測試
 */
import { describe, it, expect, vi } from 'vitest'
import { ref } from 'vue'
import { useFormDirty } from '@/composables/useFormDirty'

vi.mock('vue-router', () => ({ onBeforeRouteLeave: vi.fn() }))
vi.mock('naive-ui', () => ({ useDialog: () => ({ warning: vi.fn() }) }))

describe('useFormDirty', () => {
  const setup = () => {
    const original = ref({ bio: '舊的自介' })
    const form = ref({ bio: '舊的自介' })
    const dirty = useFormDirty(form, original, { confirmOnLeave: false, warnOnClose: false })
    return { original, form, ...dirty }
  }

  it('修改後為髒狀態', () => {
    const { form, isDirty } = setup()
    form.value.bio = '新的自介'
    expect(isDirty.value).toBe(true)
  })

  it('儲存後 setClean：以目前表單內容為基準，不再被判定為未儲存', () => {
    // originalData 仍是編輯前的舊值；若 setClean 拿它當基準，儲存後離開頁面會誤跳「有未儲存的變更」
    const { form, isDirty, setClean } = setup()
    form.value.bio = '新的自介'

    setClean()

    expect(isDirty.value).toBe(false)
    form.value.bio = '再改一次'
    expect(isDirty.value).toBe(true)
  })
})
