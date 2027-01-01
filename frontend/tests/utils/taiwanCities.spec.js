/**
 * 縣市清單與地點選單測試
 */
import { describe, it, expect } from 'vitest'
import { CITY_GROUPS, findCity, findUnlistedLocations } from '@/utils/taiwanCities'

describe('CITY_GROUPS', () => {
  it('包含 22 個縣市，名稱不重複且都有台灣範圍內的座標', () => {
    const cities = CITY_GROUPS.flatMap((group) => group.cities)

    expect(new Set(cities.map((city) => city.name)).size).toBe(22)
    expect(cities).toHaveLength(22)
    for (const city of cities) {
      expect(city.latitude).toBeGreaterThan(21)
      expect(city.latitude).toBeLessThan(27)
      expect(city.longitude).toBeGreaterThan(118)
      expect(city.longitude).toBeLessThan(123)
    }
  })
})

describe('findCity', () => {
  it('名稱完全相同才算找到', () => {
    expect(findCity('台北市')).toMatchObject({ latitude: 25.033, longitude: 121.5654 })
    expect(findCity('台北市中正區')).toBeNull()
    expect(findCity('')).toBeNull()
  })
})

describe('findUnlistedLocations', () => {
  it('列出縣市清單以外的地點，讓選單不會顯示空白', () => {
    expect(findUnlistedLocations('台北市中正區', '台灣')).toEqual(['台北市中正區', '台灣'])
  })

  it('改選縣市後仍保留原本的地點，可以再選回來', () => {
    expect(findUnlistedLocations('台北市中正區', '高雄市')).toEqual(['台北市中正區'])
  })

  it('略過空值、清單內的縣市與重複的地點', () => {
    expect(findUnlistedLocations('', undefined)).toEqual([])
    expect(findUnlistedLocations('台北市', '連江縣')).toEqual([])
    expect(findUnlistedLocations('台灣', '台灣')).toEqual(['台灣'])
  })
})
