<template>
  <el-table :data="rows" v-loading="loading" border>
    <el-table-column prop="file_name" label="文件" min-width="140" show-overflow-tooltip>
      <template #default="{ row }">{{ row.file_name || row.file_id }}</template>
    </el-table-column>
    <el-table-column label="任务名称" min-width="160" show-overflow-tooltip>
      <template #default="{ row }">
        <span :title="row.task_name">{{ row.task_name || '-' }}</span>
      </template>
    </el-table-column>
    <el-table-column label="类型" width="80" align="center">
      <template #default="{ row }">
        <el-tag v-if="row.plan_id" size="small" type="warning">流水线</el-tag>
        <el-tag v-else size="small" type="info">{{ type === 'cut' ? '切分' : '抽取' }}</el-tag>
      </template>
    </el-table-column>
    <el-table-column label="链路" min-width="100">
      <template #default="{ row }">
        <el-tag v-if="row.link_name" size="small" type="info">{{ row.link_name }}</el-tag>
        <span v-else class="text-secondary">-</span>
      </template>
    </el-table-column>
    <el-table-column label="规则" min-width="120">
      <template #default="{ row }">
        <span v-if="type === 'cut'" class="text-secondary">切分：{{ splitRuleLabel(row.split_rule) }}</span>
        <span v-else class="text-secondary" :title="row.extract_template">{{ row.extract_template || '-' }}</span>
      </template>
    </el-table-column>
    <el-table-column label="状态" width="90" align="center">
      <template #default="{ row }">
        <el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
      </template>
    </el-table-column>
    <el-table-column label="阶段" width="80" align="center">
      <template #default="{ row }">{{ stageLabel(row.stage) }}</template>
    </el-table-column>
    <el-table-column label="进度" min-width="160">
      <template #default="{ row }">
        <el-progress
          :percentage="overallProgress(row)"
          :status="progressStatus(row)"
          :stroke-width="8"
        />
        <div v-if="row.progress && Object.keys(row.progress).length" class="progress-detail">
          <span v-for="(v, k) in row.progress" :key="k" class="progress-item">{{ k }}:{{ v }}%</span>
        </div>
      </template>
    </el-table-column>
    <el-table-column label="错误" min-width="120" show-overflow-tooltip>
      <template #default="{ row }">
        <span class="text-secondary error-text">{{ row.error_msg || '-' }}</span>
      </template>
    </el-table-column>
    <el-table-column label="操作" width="260" align="center" fixed="right">
      <template #default="{ row }">
        <el-button v-if="['pending', 'processing'].includes(row.status)" link type="warning" size="small" @click="$emit('stop', row)">停止</el-button>
        <el-button v-if="row.status === 'done'" link type="primary" size="small" @click="$emit('goto', row)">{{ type === 'cut' ? '切分审核' : '抽取审核' }}</el-button>
        <el-button v-if="['failed', 'stopped'].includes(row.status)" link type="success" size="small" @click="$emit('retry', row)">重新执行</el-button>
        <el-button link size="small" @click="viewDetail(row)">详情</el-button>
        <el-button link type="danger" size="small" @click="$emit('remove', row)">删除</el-button>
      </template>
    </el-table-column>
    <template #empty><EmptyState description="暂无任务" /></template>
  </el-table>

  <!-- 详情弹窗 -->
  <el-dialog v-model="detailVisible" title="任务详情" width="560px">
    <el-descriptions v-if="current" :column="1" border size="small">
      <el-descriptions-item label="任务ID">{{ current.task_id }}</el-descriptions-item>
      <el-descriptions-item label="文件">{{ current.file_name || current.file_id }}</el-descriptions-item>
      <el-descriptions-item label="类型">{{ current.task_type === 'cut' ? '切分' : '抽取' }}</el-descriptions-item>
      <el-descriptions-item label="链路">{{ current.link_name || '-' }}</el-descriptions-item>
      <el-descriptions-item label="概念">
        <div class="link-concepts">
          <el-tag v-for="c in current.concepts || []" :key="c" size="small" type="info">{{ c }}</el-tag>
          <span v-if="!(current.concepts || []).length">-</span>
        </div>
      </el-descriptions-item>
      <el-descriptions-item label="状态">{{ statusLabel(current.status) }} / {{ stageLabel(current.stage) }}</el-descriptions-item>
      <el-descriptions-item label="错误">{{ current.error_msg || '-' }}</el-descriptions-item>
      <el-descriptions-item label="创建时间">{{ current.create_at || '-' }}</el-descriptions-item>
      <el-descriptions-item label="开始时间">{{ current.started_at || '-' }}</el-descriptions-item>
      <el-descriptions-item label="完成时间">{{ current.finished_at || '-' }}</el-descriptions-item>
    </el-descriptions>

    <!-- CSV 下载（抽取任务） -->
    <div v-if="current && current.task_type === 'extract' && current.status === 'done'" class="csv-download">
      <el-button size="small" type="primary" @click="downloadCsv('entities.csv')">下载实体 CSV</el-button>
      <el-button size="small" type="primary" @click="downloadCsv('relations.csv')">下载关系 CSV</el-button>
    </div>

    <!-- 任务日志 -->
    <div class="log-section">
      <div class="log-title">任务日志</div>
      <div v-loading="logsLoading" class="log-list">
        <div v-for="log in logs" :key="log.log_id" class="log-item">
          <span class="log-stage">{{ log.stage || '-' }}</span>
          <span class="log-msg">{{ log.message || '' }}</span>
          <span class="log-time">{{ log.create_at || '' }}</span>
        </div>
        <EmptyState v-if="!logsLoading && !logs.length" description="暂无日志" :image-size="40" />
      </div>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import EmptyState from '@/components/common/EmptyState.vue'
import { getProcessTaskLogs, downloadTaskFile } from '@/api/process'
import type { ProcessTaskResp } from '@/types/process'

defineProps<{
  rows: ProcessTaskResp[]
  loading: boolean
  type: 'cut' | 'extract'
}>()

defineEmits<{
  stop: [task: ProcessTaskResp]
  goto: [task: ProcessTaskResp]
  remove: [task: ProcessTaskResp]
  retry: [task: ProcessTaskResp]
}>()

const logs = ref<{ log_id: string; stage?: string | null; level: string; message?: string | null; create_at?: string | null }[]>([])
const logsLoading = ref(false)

const detailVisible = ref(false)
const current = ref<ProcessTaskResp | null>(null)

function statusLabel(s?: string | null): string {
  return {
    pending: '待处理', processing: '处理中', done: '完成', failed: '失败', stopped: '已停止',
    pending_review: '待审核', imported: '已入库', rejected: '已驳回',
  }[s || ''] || s || '-'
}

function statusTagType(s?: string | null) {
  return (
    {
      pending: 'info', processing: 'primary', done: 'success', failed: 'danger', stopped: 'warning',
    }[s || ''] || 'info'
  ) as 'info' | 'primary' | 'success' | 'danger' | 'warning'
}

function stageLabel(s?: string | null): string {
  return {
    preprocess: '文件前处理', cut: '切分中', embed_upload: '入库中',
    extract: '抽取中', organize: '整理中', import: '入库中',
    cut_done: '待审核', cut_failed: '切分失败',
    import_done: '已入库', rejected: '已驳回',
    extract_done: '抽取成功', extract_failed: '抽取失败',
    done: '完成', failed: '失败', review: '审核',
  }[s || ''] || s || '-'
}

function splitRuleLabel(r?: string | null): string {
  return { auto: '自动', h1: '一级标题', h2: '二级标题' }[r || ''] || r || 'auto'
}

function overallProgress(row: ProcessTaskResp): number {
  const p = row.progress || {}
  const values = Object.values(p)
  if (!values.length) return row.status === 'done' ? 100 : 0
  // 按阶段权重：每个阶段平均权重，避免单字段 100% 误判为完成
  const knownStages = row.task_type === 'cut'
    ? ['preprocess', 'cut']
    : ['preprocess', 'extract', 'conflict', 'organize']
  const weighted = knownStages.reduce((acc, stage) => {
    acc += Number(p[stage] || 0)
    return acc
  }, 0)
  const weight = knownStages.length
  return Math.min(100, Math.round(weighted / weight))
}

function progressStatus(row: ProcessTaskResp): 'exception' | 'success' | undefined {
  if (row.status === 'failed') return 'exception'
  if (row.status === 'done') return 'success'
  return undefined
}

async function viewDetail(row: ProcessTaskResp) {
  current.value = row
  detailVisible.value = true
  logs.value = []
  logsLoading.value = true
  try {
    const res = await getProcessTaskLogs(row.task_id)
    logs.value = res.logs || []
  } catch { /* 已提示 */ } finally {
    logsLoading.value = false
  }
}

async function downloadCsv(filename: string) {
  if (!current.value) return
  try {
    await downloadTaskFile(current.value.task_id, filename)
    ElMessage.success('已开始下载')
  } catch { /* 已提示 */ }
}
</script>

<style scoped>
.progress-detail {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 4px;
}
.progress-item {
  font-size: 11px;
  color: #909399;
  background: #f5f7fa;
  border-radius: 3px;
  padding: 1px 5px;
}
.error-text {
  color: #f56c6c;
}
.link-concepts {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.csv-download {
  margin-top: 12px;
  display: flex;
  gap: 8px;
}
.log-section {
  margin-top: 12px;
}
.log-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 6px;
}
.log-list {
  max-height: 200px;
  overflow-y: auto;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 8px;
}
.log-item {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 12px;
  padding: 3px 0;
  border-bottom: 1px dashed #f0f0f0;
}
.log-stage {
  color: #409eff;
  flex-shrink: 0;
  min-width: 80px;
}
.log-msg {
  color: #606266;
  flex: 1;
}
.log-time {
  color: #c0c4cc;
  flex-shrink: 0;
  font-size: 11px;
}
</style>
