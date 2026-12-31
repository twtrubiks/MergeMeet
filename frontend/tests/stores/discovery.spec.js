/**
 * Discovery Store 單元測試
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useDiscoveryStore } from '@/stores/discovery'
import apiClient from '@/api/client'

// Mock apiClient
vi.mock('@/api/client', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn()
  }
}))

describe('Discovery Store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('初始狀態', () => {
    it('應該初始化為空狀態', () => {
      const store = useDiscoveryStore()

      expect(store.candidates).toEqual([])
      expect(store.matches).toEqual([])
      expect(store.currentCandidate).toBeNull()
      expect(store.loading).toBe(false)
      expect(store.error).toBeNull()
      expect(store.lastMatchedUser).toBeNull()
    })
  })

  describe('瀏覽候選人', () => {
    it('應該成功獲取候選人列表', async () => {
      const store = useDiscoveryStore()
      const mockCandidates = [
        { id: 'user1', display_name: 'Alice', age: 25, bio: 'Hello' },
        { id: 'user2', display_name: 'Bob', age: 28, bio: 'Hi' },
        { id: 'user3', display_name: 'Charlie', age: 30, bio: 'Hey' }
      ]

      apiClient.get.mockResolvedValue({ data: mockCandidates })

      const result = await store.browseCandidates(20)

      expect(apiClient.get).toHaveBeenCalledWith('/discovery/browse', {
        params: { limit: 20 }
      })
      expect(store.candidates).toEqual(mockCandidates)
      expect(store.currentCandidate).toEqual(mockCandidates[0])
      expect(result).toEqual(mockCandidates)
      expect(store.loading).toBe(false)
    })

    it('應該處理空候選人列表', async () => {
      const store = useDiscoveryStore()

      apiClient.get.mockResolvedValue({ data: [] })

      await store.browseCandidates()

      expect(store.candidates).toEqual([])
      expect(store.currentCandidate).toBeNull()
    })

    it('應該處理獲取候選人失敗', async () => {
      const store = useDiscoveryStore()

      apiClient.get.mockRejectedValue({
        response: {
          data: {
            detail: '無法取得候選人列表'
          }
        }
      })

      await expect(store.browseCandidates()).rejects.toThrow()
      expect(store.error).toBe('無法取得候選人列表')
    })

    it('應該使用預設限制數量', async () => {
      const store = useDiscoveryStore()

      apiClient.get.mockResolvedValue({ data: [] })

      await store.browseCandidates()

      expect(apiClient.get).toHaveBeenCalledWith('/discovery/browse', {
        params: { limit: 20 }
      })
    })
  })

  describe('喜歡用戶', () => {
    it('應該成功喜歡用戶（未配對）', async () => {
      const store = useDiscoveryStore()

      store.candidates = [
        { id: 'user1', display_name: 'Alice' },
        { id: 'user2', display_name: 'Bob' }
      ]
      store.currentCandidate = store.candidates[0]

      apiClient.post.mockResolvedValue({
        data: { liked: true, is_match: false }
      })

      const result = await store.likeUser('user1')

      expect(apiClient.post).toHaveBeenCalledWith('/discovery/like/user1')
      expect(result.liked).toBe(true)
      expect(result.is_match).toBe(false)
      // likeUser 不再移除候選人，移除改由呼叫端在退場動畫後呼叫
      expect(store.candidates.length).toBe(2)
      expect(store.currentCandidate.id).toBe('user1')
    })

    it('應該成功喜歡用戶並配對成功', async () => {
      const store = useDiscoveryStore()

      store.candidates = [
        { id: 'user1', display_name: 'Alice' },
        { id: 'user2', display_name: 'Bob' }
      ]
      store.currentCandidate = store.candidates[0]

      apiClient.post.mockResolvedValue({
        data: { liked: true, is_match: true, match_id: 'match123' }
      })

      // Mock fetchMatches
      apiClient.get.mockResolvedValue({
        data: [{ match_id: 'match123', user: { id: 'user1', display_name: 'Alice' } }]
      })

      const result = await store.likeUser('user1')

      expect(result.is_match).toBe(true)
      expect(result.match_id).toBe('match123')
      expect(store.lastMatchedUser).toEqual({ id: 'user1', display_name: 'Alice' })
      expect(store.matches.length).toBe(1)
    })

    it('喜歡用戶後不應自動移除候選人（移除由呼叫端負責）', async () => {
      const store = useDiscoveryStore()

      store.candidates = [{ id: 'user1', display_name: 'Alice' }]
      store.currentCandidate = store.candidates[0]

      apiClient.post.mockResolvedValue({
        data: { liked: true, is_match: false }
      })

      await store.likeUser('user1')

      // likeUser 只負責 API 與配對處理，不移除候選人；移除改由呼叫端在退場動畫後執行
      expect(store.candidates.length).toBe(1)
      expect(store.currentCandidate.id).toBe('user1')
    })

    it('應該處理喜歡用戶失敗', async () => {
      const store = useDiscoveryStore()

      apiClient.post.mockRejectedValue({
        response: {
          data: {
            detail: '操作失敗'
          }
        }
      })

      await expect(store.likeUser('user1')).rejects.toThrow()
      expect(store.error).toBe('操作失敗')
    })
  })

  describe('跳過用戶', () => {
    it('應該成功跳過用戶', async () => {
      const store = useDiscoveryStore()

      store.candidates = [
        { id: 'user1', display_name: 'Alice' },
        { id: 'user2', display_name: 'Bob' }
      ]
      store.currentCandidate = store.candidates[0]

      apiClient.post.mockResolvedValue({ data: { success: true } })

      const result = await store.passUser('user1')

      expect(apiClient.post).toHaveBeenCalledWith('/discovery/pass/user1')
      expect(result).toBe(true)
      // passUser 不再移除候選人，移除改由呼叫端在退場動畫後呼叫
      expect(store.candidates.length).toBe(2)
      expect(store.currentCandidate.id).toBe('user1')
    })

    it('應該處理跳過用戶失敗', async () => {
      const store = useDiscoveryStore()

      apiClient.post.mockRejectedValue({
        response: {
          data: {
            detail: '操作失敗'
          }
        }
      })

      await expect(store.passUser('user1')).rejects.toThrow()
      expect(store.error).toBe('操作失敗')
    })
  })

  describe('獲取配對列表', () => {
    it('應該成功獲取配對列表', async () => {
      const store = useDiscoveryStore()
      const mockMatches = [
        { match_id: 'match1', user: { id: 'user1', display_name: 'Alice' } },
        { match_id: 'match2', user: { id: 'user2', display_name: 'Bob' } }
      ]

      apiClient.get.mockResolvedValue({ data: mockMatches })

      const result = await store.fetchMatches()

      expect(apiClient.get).toHaveBeenCalledWith('/discovery/matches')
      expect(store.matches).toEqual(mockMatches)
      expect(result).toEqual(mockMatches)
    })

    it('應該處理獲取配對列表失敗', async () => {
      const store = useDiscoveryStore()

      apiClient.get.mockRejectedValue({
        response: {
          data: {
            detail: '無法取得配對列表'
          }
        }
      })

      await expect(store.fetchMatches()).rejects.toThrow()
      expect(store.error).toBe('無法取得配對列表')
    })
  })

  describe('取消配對', () => {
    it('應該成功取消配對', async () => {
      const store = useDiscoveryStore()

      store.matches = [
        { match_id: 'match1', user: { id: 'user1' } },
        { match_id: 'match2', user: { id: 'user2' } }
      ]

      apiClient.delete.mockResolvedValue({ status: 204 })

      const result = await store.unmatch('match1')

      expect(apiClient.delete).toHaveBeenCalledWith('/discovery/unmatch/match1')
      expect(result).toBe(true)
      expect(store.matches.length).toBe(1)
      expect(store.matches[0].match_id).toBe('match2')
    })

    it('應該處理取消配對失敗', async () => {
      const store = useDiscoveryStore()

      apiClient.delete.mockRejectedValue({
        response: {
          data: {
            detail: '取消配對失敗'
          }
        }
      })

      await expect(store.unmatch('match1')).rejects.toThrow()
      expect(store.error).toBe('取消配對失敗')
    })
  })

  describe('移除當前候選人', () => {
    it('應該移除當前候選人並切換到下一個', () => {
      const store = useDiscoveryStore()

      store.candidates = [
        { id: 'user1', display_name: 'Alice' },
        { id: 'user2', display_name: 'Bob' },
        { id: 'user3', display_name: 'Charlie' }
      ]
      store.currentCandidate = store.candidates[0]

      store.removeCurrentCandidate()

      expect(store.candidates.length).toBe(2)
      expect(store.currentCandidate.id).toBe('user2')
    })

    it('應該在移除最後一個候選人時設置 currentCandidate 為 null', () => {
      const store = useDiscoveryStore()

      store.candidates = [{ id: 'user1', display_name: 'Alice' }]
      store.currentCandidate = store.candidates[0]

      store.removeCurrentCandidate()

      expect(store.candidates).toEqual([])
      expect(store.currentCandidate).toBeNull()
    })
  })

  describe('清除上次配對', () => {
    it('應該清除 lastMatchedUser', () => {
      const store = useDiscoveryStore()

      store.lastMatchedUser = { id: 'user1', display_name: 'Alice' }

      store.clearLastMatch()

      expect(store.lastMatchedUser).toBeNull()
    })
  })

  describe('Computed 屬性', () => {
    it('hasCandidates 應該正確判斷是否有候選人', () => {
      const store = useDiscoveryStore()

      expect(store.hasCandidates).toBe(false)

      store.candidates = [{ id: 'user1' }]

      expect(store.hasCandidates).toBe(true)
    })

    it('hasMatches 應該正確判斷是否有配對', () => {
      const store = useDiscoveryStore()

      expect(store.hasMatches).toBe(false)

      store.matches = [{ match_id: 'match1' }]

      expect(store.hasMatches).toBe(true)
    })

    it('matchCount 應該正確計算配對數量', () => {
      const store = useDiscoveryStore()

      expect(store.matchCount).toBe(0)

      store.matches = [{ match_id: 'match1' }, { match_id: 'match2' }, { match_id: 'match3' }]

      expect(store.matchCount).toBe(3)
    })
  })

  describe('錯誤處理', () => {
    it('應該正確清除錯誤訊息', () => {
      const store = useDiscoveryStore()

      store.error = '某個錯誤訊息'

      store.clearError()

      expect(store.error).toBeNull()
    })
  })

  describe('重置 Store', () => {
    it('應該正確重置所有狀態', () => {
      const store = useDiscoveryStore()

      // 設置一些狀態
      store.candidates = [{ id: 'user1' }]
      store.matches = [{ match_id: 'match1' }]
      store.currentCandidate = { id: 'user1' }
      store.lastMatchedUser = { id: 'user2' }
      store.error = 'Some error'

      store.$reset()

      expect(store.candidates).toEqual([])
      expect(store.matches).toEqual([])
      expect(store.currentCandidate).toBeNull()
      expect(store.lastMatchedUser).toBeNull()
      expect(store.error).toBeNull()
      expect(store.loading).toBe(false)
    })
  })
  describe('expandSuggestions', () => {
    const distanceSuggestion = {
      type: 'distance',
      current_max_distance_km: 50,
      suggested_max_distance_km: 100,
      additional_candidates: 12
    }
    const ageSuggestion = {
      type: 'age',
      current_min_age: 22,
      current_max_age: 27,
      suggested_min_age: 18,
      suggested_max_age: 32,
      additional_candidates: 3
    }

    it('應該取得空池放寬建議', async () => {
      const store = useDiscoveryStore()
      apiClient.get.mockResolvedValue({ data: { suggestions: [distanceSuggestion] } })

      const result = await store.fetchExpandSuggestions()

      expect(apiClient.get).toHaveBeenCalledWith('/discovery/expand-suggestions')
      expect(result).toEqual([distanceSuggestion])
      expect(store.expandSuggestions).toEqual([distanceSuggestion])
    })

    it('取得建議失敗時應回傳空陣列而不拋錯（建議為加值功能）', async () => {
      const store = useDiscoveryStore()
      store.expandSuggestions = [distanceSuggestion]
      apiClient.get.mockRejectedValue(new Error('Network Error'))

      const result = await store.fetchExpandSuggestions()

      expect(result).toEqual([])
      expect(store.expandSuggestions).toEqual([])
    })

    it('套用距離建議應 PATCH 偏好並重新載入候選人', async () => {
      const store = useDiscoveryStore()
      store.expandSuggestions = [distanceSuggestion]
      apiClient.patch.mockResolvedValue({ data: {} })
      apiClient.get.mockResolvedValue({ data: [{ user_id: 'u1', display_name: 'Far' }] })

      await store.applyExpandSuggestion(distanceSuggestion)

      expect(apiClient.patch).toHaveBeenCalledWith('/profile', { max_distance_km: 100 })
      expect(apiClient.get).toHaveBeenCalledWith('/discovery/browse', { params: { limit: 20 } })
      expect(store.candidates).toHaveLength(1)
      expect(store.expandSuggestions).toEqual([])
    })

    it('套用年齡建議應 PATCH 年齡區間', async () => {
      const store = useDiscoveryStore()
      apiClient.patch.mockResolvedValue({ data: {} })
      apiClient.get.mockResolvedValue({ data: [] })

      await store.applyExpandSuggestion(ageSuggestion)

      expect(apiClient.patch).toHaveBeenCalledWith('/profile', {
        min_age_preference: 18,
        max_age_preference: 32
      })
    })

    it('套用建議失敗時應設定錯誤並拋出', async () => {
      const store = useDiscoveryStore()
      apiClient.patch.mockRejectedValue({ response: { data: { detail: '更新失敗' } } })

      await expect(store.applyExpandSuggestion(distanceSuggestion)).rejects.toBeDefined()
      expect(store.error).toBe('更新失敗')
      expect(apiClient.get).not.toHaveBeenCalled()
    })

    it('$reset 應清除建議', () => {
      const store = useDiscoveryStore()
      store.expandSuggestions = [distanceSuggestion]

      store.$reset()

      expect(store.expandSuggestions).toEqual([])
    })
  })

  describe('誰喜歡我（Likes You）', () => {
    const mockLikers = [
      { user_id: 'user1', display_name: 'Alice', age: 25 },
      { user_id: 'user2', display_name: 'Bob', age: 28 }
    ]

    it('應該成功取得誰喜歡我列表', async () => {
      const store = useDiscoveryStore()
      apiClient.get.mockResolvedValue({ data: mockLikers })

      const result = await store.fetchLikesYou()

      expect(apiClient.get).toHaveBeenCalledWith('/discovery/likes-you')
      expect(store.likesYou).toEqual(mockLikers)
      expect(store.hasLikesYou).toBe(true)
      expect(result).toEqual(mockLikers)
      expect(store.likesYouLoading).toBe(false)
    })

    it('應該處理取得列表失敗', async () => {
      const store = useDiscoveryStore()
      apiClient.get.mockRejectedValue({
        response: { data: { detail: '無法取得誰喜歡我列表' } }
      })

      await expect(store.fetchLikesYou()).rejects.toBeDefined()
      expect(store.error).toBe('無法取得誰喜歡我列表')
    })

    it('removeFromLikesYou 應該移除指定用戶', () => {
      const store = useDiscoveryStore()
      store.likesYou = [...mockLikers]

      store.removeFromLikesYou('user1')

      expect(store.likesYou).toHaveLength(1)
      expect(store.likesYou[0].user_id).toBe('user2')
    })

    it('likeUser 帶 sourceCard 時配對成功應以其顯示彈窗（供誰喜歡我頁使用）', async () => {
      const store = useDiscoveryStore()
      const sourceCard = { user_id: 'user1', display_name: 'Alice' }
      store.currentCandidate = { user_id: 'other', display_name: 'Other' }

      apiClient.post.mockResolvedValue({
        data: { liked: true, is_match: true, match_id: 'match123' }
      })
      apiClient.get.mockResolvedValue({ data: [] }) // fetchMatches

      await store.likeUser('user1', sourceCard)

      expect(store.lastMatchedUser).toEqual(sourceCard)
    })

    it('$reset 應清除誰喜歡我狀態', () => {
      const store = useDiscoveryStore()
      store.likesYou = [...mockLikers]

      store.$reset()

      expect(store.likesYou).toEqual([])
    })
  })

  describe('收回上一位（Rewind）', () => {
    const aliceCard = { user_id: 'user1', display_name: 'Alice' }

    it('從卡堆跳過時應記住該卡供收回', async () => {
      const store = useDiscoveryStore()
      store.candidates = [aliceCard]
      store.currentCandidate = aliceCard
      apiClient.post.mockResolvedValue({ data: { passed: true } })

      await store.passUser('user1')

      expect(store.lastPassedCandidate).toEqual(aliceCard)
      expect(store.canRewind).toBe(true)
    })

    it('非卡堆跳過（誰喜歡我頁）不應記住卡片', async () => {
      const store = useDiscoveryStore()
      store.currentCandidate = { user_id: 'other', display_name: 'Other' }
      apiClient.post.mockResolvedValue({ data: { passed: true } })

      await store.passUser('user1')

      expect(store.lastPassedCandidate).toBeNull()
      expect(store.canRewind).toBe(false)
    })

    it('收回應刪除跳過記錄並把卡片放回卡堆頂端', async () => {
      const store = useDiscoveryStore()
      store.candidates = [{ user_id: 'user2', display_name: 'Bob' }]
      store.currentCandidate = store.candidates[0]
      store.lastPassedCandidate = aliceCard
      apiClient.delete.mockResolvedValue({ data: { rewound: true } })

      const card = await store.rewindLastPass()

      expect(apiClient.delete).toHaveBeenCalledWith('/discovery/pass/user1')
      expect(card).toEqual(aliceCard)
      expect(store.candidates[0]).toEqual(aliceCard)
      expect(store.currentCandidate).toEqual(aliceCard)
      expect(store.lastPassedCandidate).toBeNull()
    })

    it('沒有可收回的卡片時應回 null 且不呼叫 API', async () => {
      const store = useDiscoveryStore()

      const card = await store.rewindLastPass()

      expect(card).toBeNull()
      expect(apiClient.delete).not.toHaveBeenCalled()
    })

    it('後端回 404（記錄已被清理）視同成功，仍放回卡片', async () => {
      const store = useDiscoveryStore()
      store.lastPassedCandidate = aliceCard
      apiClient.delete.mockRejectedValue({ response: { status: 404 } })

      const card = await store.rewindLastPass()

      expect(card).toEqual(aliceCard)
      expect(store.candidates[0]).toEqual(aliceCard)
      expect(store.lastPassedCandidate).toBeNull()
    })

    it('其他錯誤應設定錯誤並拋出，不放回卡片', async () => {
      const store = useDiscoveryStore()
      store.lastPassedCandidate = aliceCard
      apiClient.delete.mockRejectedValue({
        response: { status: 500, data: { detail: '撤銷失敗' } }
      })

      await expect(store.rewindLastPass()).rejects.toBeDefined()
      expect(store.error).toBe('撤銷失敗')
      expect(store.candidates).toEqual([])
      expect(store.lastPassedCandidate).toEqual(aliceCard)
    })

    it('$reset 應清除收回狀態', () => {
      const store = useDiscoveryStore()
      store.lastPassedCandidate = aliceCard

      store.$reset()

      expect(store.lastPassedCandidate).toBeNull()
      expect(store.canRewind).toBe(false)
    })
  })

  describe('卡堆與動作結果的一致性', () => {
    const card = (id) => ({ user_id: id, display_name: id })

    it('配對成功但重新取得配對列表失敗：喜歡仍算成功，不留下錯誤', async () => {
      const store = useDiscoveryStore()
      store.candidates = [card('user1')]
      store.currentCandidate = card('user1')
      apiClient.post.mockResolvedValue({ data: { liked: true, is_match: true, match_id: 'm1' } })
      apiClient.get.mockRejectedValue(new Error('network'))

      const result = await store.likeUser('user1')

      expect(result.is_match).toBe(true)
      expect(store.lastMatchedUser.user_id).toBe('user1')
      expect(store.error).toBeNull()
    })

    it('晚到的 browse 回應不會把剛喜歡／跳過的人放回卡堆', async () => {
      const store = useDiscoveryStore()
      apiClient.post.mockResolvedValue({ data: { liked: true, is_match: false } })
      await store.likeUser('user1')
      await store.passUser('user2')
      apiClient.get.mockResolvedValue({ data: [card('user1'), card('user2'), card('user3')] })

      await store.browseCandidates()

      expect(store.candidates.map((c) => c.user_id)).toEqual(['user3'])
      expect(store.currentCandidate.user_id).toBe('user3')
    })

    it('收回跳過後，該用戶可以再次出現在卡堆', async () => {
      const store = useDiscoveryStore()
      store.candidates = [card('user2')]
      store.currentCandidate = card('user2')
      apiClient.post.mockResolvedValue({ data: { passed: true } })
      await store.passUser('user2')
      apiClient.delete.mockResolvedValue({ data: { rewound: true } })
      await store.rewindLastPass()
      apiClient.get.mockResolvedValue({ data: [card('user2')] })

      await store.browseCandidates()

      expect(store.candidates.map((c) => c.user_id)).toEqual(['user2'])
    })

    it('removeCandidate 依 user_id 移除，不受卡堆順序改變影響', () => {
      const store = useDiscoveryStore()
      store.candidates = [card('a'), card('b'), card('c')]
      store.currentCandidate = card('a')

      store.removeCandidate('b')

      expect(store.candidates.map((c) => c.user_id)).toEqual(['a', 'c'])
      expect(store.currentCandidate.user_id).toBe('a')
    })
  })
})
