/**
 * 探索頁：喜歡與跳過的回饋
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { shallowMount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'

const { api, message } = vi.hoisted(() => ({
  api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
  message: { success: vi.fn(), error: vi.fn(), warning: vi.fn() }
}))

vi.mock('@/api/client', () => ({ default: api }))
vi.mock('naive-ui', async (importOriginal) => ({
  ...(await importOriginal()),
  useMessage: () => message
}))

import Discovery from '@/views/Discovery.vue'

const candidates = ['a', 'b', 'c', 'd', 'e', 'f', 'g'].map((id) => ({
  user_id: id,
  display_name: `用戶 ${id}`,
  age: 25,
  interests: [],
  photos: []
}))

// 讓進行中的請求停在半路，才能檢查退場當下的畫面
const deferred = () => {
  let resolve, reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

describe('Discovery 喜歡與跳過', () => {
  let wrapper
  let request

  const button = (text) => wrapper.findAll('.action-btn').find((b) => b.text().includes(text))
  const shownUser = () => wrapper.get('.candidate').attributes('aria-label')

  beforeEach(async () => {
    vi.useFakeTimers()
    vi.clearAllMocks()
    window.scrollTo = vi.fn()
    setActivePinia(createPinia())
    api.get.mockResolvedValue({ data: candidates })
    request = deferred()
    api.post.mockReturnValue(request.promise)
    wrapper = shallowMount(Discovery, {
      attachTo: document.body,
      global: { mocks: { $router: { push: vi.fn() } } }
    })
    await vi.advanceTimersByTimeAsync(0)
  })

  afterEach(() => {
    wrapper.unmount()
    vi.useRealTimers()
  })

  it('喜歡：畫面中央出現愛心，卡片用喜歡的退場，完成後換下一位', async () => {
    expect(shownUser()).toContain('用戶 a')

    await button('喜歡').trigger('click')
    expect(api.post).toHaveBeenCalledWith('/discovery/like/a')
    expect(wrapper.find('.like-mark').exists()).toBe(true)
    expect(wrapper.get('.candidate').classes()).toContain('exit-like')
    expect(button('喜歡').classes()).toContain('picked')

    request.resolve({ data: { liked: true, is_match: false } })
    await vi.advanceTimersByTimeAsync(700)
    expect(shownUser()).toContain('用戶 b')
    expect(wrapper.get('.candidate').classes()).toEqual(['candidate'])
    expect(button('喜歡').classes()).not.toContain('picked')
  })

  it('跳過：不出現愛心，且比喜歡更快換下一位', async () => {
    await button('跳過').trigger('click')
    expect(api.post).toHaveBeenCalledWith('/discovery/pass/a')
    expect(wrapper.find('.like-mark').exists()).toBe(false)
    expect(wrapper.get('.candidate').classes()).toContain('exit-pass')

    request.resolve({ data: {} })
    await vi.advanceTimersByTimeAsync(300)
    expect(shownUser()).toContain('用戶 b')
  })

  it('喜歡失敗：全程不出現載入失敗畫面，同一位放回原位並顯示原因', async () => {
    await button('喜歡').trigger('click')
    request.reject({
      response: { status: 429, data: { detail: { message: '今日喜歡次數已達上限' } } }
    })
    await vi.advanceTimersByTimeAsync(100)
    await nextTick()
    expect(wrapper.find('.candidate').exists()).toBe(true)

    await vi.advanceTimersByTimeAsync(700)
    expect(shownUser()).toContain('用戶 a')
    expect(wrapper.get('.candidate').classes()).toEqual(['candidate'])
    expect(message.error).toHaveBeenCalledWith('今日喜歡次數已達上限')
  })

  it('收回失敗：只提示錯誤，不把整頁換成載入失敗畫面', async () => {
    await button('跳過').trigger('click')
    request.resolve({ data: {} })
    await vi.advanceTimersByTimeAsync(300)

    api.delete.mockRejectedValue({ response: { status: 500, data: { detail: '伺服器忙碌' } } })
    await button('收回').trigger('click')
    await vi.advanceTimersByTimeAsync(0)
    expect(message.error).toHaveBeenCalledWith('伺服器忙碌')
    expect(shownUser()).toContain('用戶 b')
  })
})
