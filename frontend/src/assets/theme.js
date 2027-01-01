/**
 * Naive UI 主題設定
 * 數值對應 styles/tokens.css 的品牌色與語意色，改色時兩邊要一起改
 * （Naive UI 會在 JS 裡運算顏色，不能直接吃 CSS 變數）。
 */
export const themeOverrides = {
  common: {
    primaryColor: '#e11d48',
    primaryColorHover: '#be123c',
    primaryColorPressed: '#9f1239',
    primaryColorSuppl: '#f43f5e',
    successColor: '#15803d',
    successColorHover: '#166534',
    successColorPressed: '#14532d',
    successColorSuppl: '#22c55e',
    warningColor: '#b45309',
    warningColorHover: '#92400e',
    warningColorPressed: '#78350f',
    warningColorSuppl: '#f59e0b',
    errorColor: '#b42318',
    errorColorHover: '#912018',
    errorColorPressed: '#7a271a',
    errorColorSuppl: '#d92d20',
    infoColor: '#52464a',
    infoColorHover: '#2d2226',
    infoColorPressed: '#2d2226',
    infoColorSuppl: '#6b5e62',
    textColorBase: '#2d2226',
    textColor1: '#2d2226',
    textColor2: '#2d2226',
    textColor3: '#6b5e62',
    borderColor: '#e6d8da',
    dividerColor: '#f4eaeb',
    borderRadius: '12px',
    borderRadiusSmall: '8px',
    fontFamily:
      "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'PingFang TC', 'Noto Sans TC', 'Noto Sans CJK TC', 'Microsoft JhengHei', sans-serif"
  },
  // 未讀數字是品牌提示，不是錯誤
  Badge: { color: '#e11d48' },
  Tabs: { tabFontWeightActive: '700', tabFontSizeMedium: '16px' }
}
