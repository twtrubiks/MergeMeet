<template>
  <div class="page page--narrow">
    <PageHeader title="舉報與申訴紀錄" back-to="/settings" back-label="返回設定" />

    <n-tabs v-model:value="activeTab" type="line" class="record-tabs">
      <n-tab name="reports">舉報紀錄</n-tab>
      <n-tab name="appeals">照片申訴</n-tab>
    </n-tabs>

    <!-- 載入中 -->
    <HeartLoader v-if="safetyStore.loading" text="載入紀錄..." />

    <!-- 空狀態 -->
    <EmptyState
      v-else-if="records.length === 0"
      :icon="activeTab === 'reports' ? 'clipboard' : 'camera'"
      :title="activeTab === 'reports' ? '暫無舉報紀錄' : '暫無申訴紀錄'"
      :message="activeTab === 'reports' ? '您尚未提交任何舉報' : '您尚未提交任何照片申訴'"
    />

    <template v-else>
      <div v-for="record in records" :key="record.id" class="card">
        <div class="record-header">
          <span class="record-type">{{ record.type }}</span>
          <Badge :variant="record.status.variant">{{ record.status.text }}</Badge>
        </div>

        <p class="record-reason">{{ record.reason }}</p>

        <!-- 管理員回覆 -->
        <div v-if="record.adminResponse" class="admin-response">
          <strong>管理員回覆</strong>
          <p>{{ record.adminResponse }}</p>
        </div>

        <p class="record-time">
          {{ formatTime(record.createdAt) }}
          <template v-if="record.reviewedAt">・審核於 {{ formatTime(record.reviewedAt) }}</template>
        </p>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, onMounted, watch } from 'vue'
import { NTab, NTabs } from 'naive-ui'
import { useSafetyStore } from '@/stores/safety'
import Badge from '@/components/ui/Badge.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import HeartLoader from '@/components/ui/HeartLoader.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { logger } from '@/utils/logger'

const safetyStore = useSafetyStore()

// Tab 狀態
const activeTab = ref('reports')

const REPORT_TYPES = {
  INAPPROPRIATE: '不當內容',
  HARASSMENT: '騷擾行為',
  FAKE: '假帳號',
  SCAM: '詐騙',
  OTHER: '其他'
}

const REPORT_STATUSES = {
  PENDING: { text: '處理中', variant: 'warning' },
  UNDER_REVIEW: { text: '審核中', variant: 'warning' },
  RESOLVED: { text: '已處理', variant: 'success' },
  DISMISSED: { text: '已駁回', variant: 'default' }
}

const APPEAL_TYPES = {
  PHOTO: '照片申訴',
  MESSAGE: '訊息申訴',
  PROFILE: '個人檔案申訴'
}

const APPEAL_STATUSES = {
  PENDING: { text: '處理中', variant: 'warning' },
  APPROVED: { text: '已通過', variant: 'success' },
  REJECTED: { text: '已駁回', variant: 'danger' }
}

const statusOf = (map, status) => map[status] || { text: status, variant: 'default' }

/** 舉報與申訴整理成同一種顯示格式 */
const records = computed(() => {
  if (activeTab.value === 'reports') {
    return safetyStore.myReports.map((report) => ({
      id: report.id,
      type: REPORT_TYPES[report.report_type] || report.report_type,
      status: statusOf(REPORT_STATUSES, report.status),
      reason: report.reason,
      createdAt: report.created_at
    }))
  }
  return safetyStore.myAppeals.map((appeal) => ({
    id: appeal.id,
    type: APPEAL_TYPES[appeal.appeal_type] || appeal.appeal_type,
    status: statusOf(APPEAL_STATUSES, appeal.status),
    reason: appeal.reason,
    adminResponse: appeal.admin_response,
    createdAt: appeal.created_at,
    reviewedAt: appeal.reviewed_at
  }))
})

/**
 * 格式化時間
 */
const formatTime = (timestamp) => {
  if (!timestamp) return ''
  const date = new Date(timestamp)
  return date.toLocaleString('zh-TW', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}

/**
 * 載入資料
 */
const loadData = async () => {
  try {
    if (activeTab.value === 'reports') {
      await safetyStore.fetchMyReports()
    } else {
      await safetyStore.fetchMyAppeals()
    }
  } catch (error) {
    logger.error('[MyReports] Failed to fetch data:', error)
  }
}

// 監聽 Tab 切換
watch(activeTab, () => {
  loadData()
})

// Lifecycle
onMounted(() => {
  loadData()
})
</script>

<style scoped>
.record-tabs {
  margin-bottom: var(--space-5);
}

.record-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.record-type {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-bold);
}

.record-reason {
  margin-top: var(--space-2);
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}

.admin-response {
  margin-top: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--color-surface-muted);
  font-size: var(--font-size-sm);
  overflow-wrap: anywhere;
}

.record-time {
  margin-top: var(--space-3);
  font-size: 0.8125rem;
  color: var(--color-text-muted);
}
</style>
