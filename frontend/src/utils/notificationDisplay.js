import { NotificationType } from '@/stores/notification'

/**
 * 通知類型對應的圖示與色調（導覽列鈴鐺與通知中心共用）
 * tone：message 中性、match / liked 為「喜歡」色，default 中性
 */
const DISPLAY = {
  [NotificationType.NEW_MESSAGE]: { icon: 'chat', tone: 'message' },
  [NotificationType.NEW_MATCH]: { icon: 'heart', tone: 'match' },
  [NotificationType.SOMEONE_LIKED_YOU]: { icon: 'heart-half', tone: 'liked' }
}

const DEFAULT_DISPLAY = { icon: 'info', tone: 'default' }

/**
 * @param {string} type - 通知類型
 * @returns {{ icon: string, tone: string }}
 */
export const notificationDisplay = (type) => DISPLAY[type] || DEFAULT_DISPLAY
