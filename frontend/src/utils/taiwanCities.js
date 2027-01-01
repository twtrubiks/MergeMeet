/**
 * 台灣縣市清單：地點選單的選項，以及沒有 GPS 定位時使用的中心點座標
 */
export const CITY_GROUPS = [
  {
    label: '北部',
    cities: [
      { name: '台北市', latitude: 25.033, longitude: 121.5654 },
      { name: '新北市', latitude: 25.012, longitude: 121.4659 },
      { name: '基隆市', latitude: 25.1276, longitude: 121.7392 },
      { name: '桃園市', latitude: 24.9936, longitude: 121.301 },
      { name: '新竹市', latitude: 24.8138, longitude: 120.9675 },
      { name: '新竹縣', latitude: 24.8387, longitude: 121.0177 }
    ]
  },
  {
    label: '中部',
    cities: [
      { name: '苗栗縣', latitude: 24.5602, longitude: 120.8214 },
      { name: '台中市', latitude: 24.1477, longitude: 120.6736 },
      { name: '彰化縣', latitude: 24.0518, longitude: 120.5161 },
      { name: '南投縣', latitude: 23.9609, longitude: 120.9719 },
      { name: '雲林縣', latitude: 23.7092, longitude: 120.4313 }
    ]
  },
  {
    label: '南部',
    cities: [
      { name: '嘉義市', latitude: 23.48, longitude: 120.4491 },
      { name: '嘉義縣', latitude: 23.4518, longitude: 120.2554 },
      { name: '台南市', latitude: 22.9997, longitude: 120.227 },
      { name: '高雄市', latitude: 22.6273, longitude: 120.3014 },
      { name: '屏東縣', latitude: 22.5519, longitude: 120.5487 }
    ]
  },
  {
    label: '東部',
    cities: [
      { name: '宜蘭縣', latitude: 24.7021, longitude: 121.7378 },
      { name: '花蓮縣', latitude: 23.9871, longitude: 121.6015 },
      { name: '台東縣', latitude: 22.7583, longitude: 121.1444 }
    ]
  },
  {
    label: '離島',
    cities: [
      { name: '澎湖縣', latitude: 23.5712, longitude: 119.5793 },
      { name: '金門縣', latitude: 24.4324, longitude: 118.317 },
      { name: '連江縣', label: '連江縣（馬祖）', latitude: 26.1605, longitude: 119.9515 }
    ]
  }
]

const ALL_CITIES = CITY_GROUPS.flatMap((group) => group.cities)

/** 依名稱找縣市，名稱要完全相同；找不到回傳 null */
export const findCity = (name) => ALL_CITIES.find((city) => city.name === name) ?? null

/**
 * 找出不在縣市清單內的地點（例如「台北市中正區」，或 GPS 定位不到縣市時的「台灣」）
 * 選單要把它們也列為選項，否則會顯示成空白，看起來像沒填過
 */
export const findUnlistedLocations = (...names) => [
  ...new Set(names.filter((name) => name && !findCity(name)))
]
