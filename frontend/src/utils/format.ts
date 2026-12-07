/** 通用格式化工具 */
import dayjs from 'dayjs'

/** 字节数转可读大小 */
export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || isNaN(bytes)) return '-'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit++
  }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`
}

/** 日期格式化 */
export function formatDateTime(value: string | number | Date | null | undefined): string {
  if (!value) return '-'
  return dayjs(value).format('YYYY-MM-DD HH:mm:ss')
}

export function formatDate(value: string | number | Date | null | undefined): string {
  if (!value) return '-'
  return dayjs(value).format('YYYY-MM-DD')
}

/** 相对时间（今天/昨天/N 天前） */
export function formatRelativeTime(value: string | number | Date | null | undefined): string {
  if (!value) return ''
  const target = dayjs(value)
  const now = dayjs()
  const diffDays = now.startOf('day').diff(target.startOf('day'), 'day')
  if (diffDays === 0) return target.format('HH:mm')
  if (diffDays === 1) return `昨天 ${target.format('HH:mm')}`
  if (diffDays < 7) return `${diffDays} 天前`
  return target.format('YYYY-MM-DD')
}

/** 文件状态 → 标签配置 */
import type { FileStatus } from '@/types/common'
const FILE_STATUS_MAP: Record<string, { label: string; type: 'primary' | 'success' | 'warning' | 'danger' | 'info' }> = {
  uploading: { label: '上传中', type: 'info' },
  slicing: { label: '切分中', type: 'primary' },
  extracting: { label: '抽取中', type: 'warning' },
  importing: { label: '入图中', type: 'warning' },
  done: { label: '完成', type: 'success' },
  failed: { label: '失败', type: 'danger' },
}
export function fileStatusOption(status: FileStatus | string): { label: string; type: 'primary' | 'success' | 'warning' | 'danger' | 'info' } {
  return FILE_STATUS_MAP[status] || { label: status || '-', type: 'info' }
}

/** 审核状态 → 标签配置 */
import type { ReviewStatus } from '@/types/common'
const REVIEW_STATUS_MAP: Record<string, { label: string; type: 'primary' | 'success' | 'warning' | 'danger' | 'info' }> = {
  pending: { label: '待审核', type: 'warning' },
  approved: { label: '已通过', type: 'success' },
  rejected: { label: '已驳回', type: 'danger' },
}
export function reviewStatusOption(status: ReviewStatus | string): { label: string; type: 'primary' | 'success' | 'warning' | 'danger' | 'info' } {
  return REVIEW_STATUS_MAP[status] || { label: status || '-', type: 'info' }
}

/** 截断文本 */
export function truncate(text: string | null | undefined, len = 50): string {
  if (!text) return ''
  return text.length > len ? text.slice(0, len) + '…' : text
}
