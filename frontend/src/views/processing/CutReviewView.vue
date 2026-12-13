<template>
  <div class="page-container">
    <PageHeader title="切分审核" />

    <!-- 任务列表 + 筛选 -->
    <div class="page-card">
      <div class="toolbar">
        <el-input v-model="filterKeyword" placeholder="按任务名称搜索" clearable size="small" style="width: 220px" @input="loadTasks" />
        <el-select v-model="filterStatus" placeholder="审核状态（全部）" clearable size="small" style="width: 160px" @change="loadTasks">
          <el-option value="processing" label="进行中" />
          <el-option value="done" label="待审核" />
          <el-option value="imported" label="已入库" />
          <el-option value="rejected" label="已驳回" />
          <el-option value="failed" label="已失败" />
          <el-option value="stopped" label="已停止" />
        </el-select>
        <el-button :icon="Refresh" size="small" @click="loadTasks">刷新</el-button>
      </div>

      <el-table :data="tasks" v-loading="fileLoading" border>
        <el-table-column prop="task_name" label="任务名称" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.task_name || '-' }}</template>
        </el-table-column>
        <el-table-column prop="file_name" label="文件名" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.file_name || row.file_id }}</template>
        </el-table-column>
        <el-table-column label="审核状态" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="切分时间" width="160">
          <template #default="{ row }">{{ formatTime(row.finished_at || row.create_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" align="center">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click="openTaskDetail(row)">进入审核</el-button>
          </template>
        </el-table-column>
        <template #empty><EmptyState description="暂无切分任务" /></template>
      </el-table>
    </div>

    <!-- 任务详情弹窗 -->
    <el-dialog v-model="detailVisible" :title="detailTitle" width="90%" top="4vh" class="cut-detail-dialog" destroy-on-close>
      <div v-if="currentTask" class="detail-body">
        <!-- 顶部：任务信息 + 整体审核 -->
        <div class="detail-toolbar">
          <div class="task-meta">
            <span class="meta-name">{{ currentTask.task_name }}</span>
            <el-tag :type="statusTagType(currentTask.status)" size="small">{{ statusLabel(currentTask.status) }}</el-tag>
            <span v-if="currentTask.status === 'rejected' && currentTask.error_msg" class="reject-reason">驳回理由：{{ currentTask.error_msg }}</span>
          </div>
          <div class="review-actions">
            <el-button :icon="Refresh" size="small" :loading="reSplitting" @click="reSplit">重新切分</el-button>
            <el-button size="small" type="primary" :disabled="currentTask.status === 'imported'" @click="openAddSegment">新增片段</el-button>
            <el-button type="success" size="small" :loading="approving" :disabled="currentTask.status === 'imported'" @click="approve(1)">审核通过</el-button>
            <el-button type="danger" size="small" :loading="approving" @click="approve(0)">审核驳回</el-button>
          </div>
        </div>

        <!-- 片段概览 + 编辑 -->
        <div class="split-body">
          <div class="overview-panel">
            <div class="panel-title">片段概览（{{ overview.length }}）</div>
            <div v-loading="overviewLoading" class="overview-list">
              <div
                v-for="item in overview"
                :key="item.segments_id"
                class="overview-item"
                :class="{ active: item.segments_id === activeSegmentId }"
                @click="selectSegment(item.segments_id)"
              >
                <span class="overview-sort">#{{ item.sort_id }}</span>
                <span class="overview-title" :title="item.title || '（无标题）'">{{ item.title || '（无标题）' }}</span>
              </div>
              <EmptyState v-if="!overview.length && !overviewLoading" description="暂无片段" :image-size="50" />
            </div>
          </div>

          <div class="editor-panel">
            <EmptyState v-if="!segment && !segmentLoading" description="请选择左侧片段" :image-size="50" />
            <div v-else-if="segment" v-loading="segmentLoading">
              <el-form label-width="80px">
                <el-form-item label="页码">
                  <el-tag size="small" type="info">{{ segment.page ?? '未知' }}</el-tag>
                </el-form-item>
                <el-form-item label="片段内容">
                  <el-radio-group v-model="contentMode" size="small" class="mb-8">
                    <el-radio-button value="edit">编辑</el-radio-button>
                    <el-radio-button value="preview">MD 预览</el-radio-button>
                  </el-radio-group>
                  <el-input v-if="contentMode === 'edit'" v-model="form.content" type="textarea" :rows="10" placeholder="片段内容（支持 Markdown）" :disabled="isReadonly" />
                  <div v-else class="md-preview" v-html="renderMd(form.content)" />
                </el-form-item>
                <el-form-item label="摘要">
                  <el-input v-model="form.abstract" type="textarea" :rows="3" placeholder="片段摘要" :disabled="isReadonly" />
                </el-form-item>
              </el-form>

              <div class="editor-actions">
                <el-button type="primary" :loading="saving" :disabled="isReadonly" @click="saveSegment">保存修改</el-button>
                <el-button type="danger" plain :loading="deleting" @click="removeSegment">删除片段</el-button>
                <el-button :loading="embedding" :disabled="isReadonly" @click="embedCurrentSegment">存入 Milvus</el-button>
                <span v-if="isReadonly" class="readonly-hint">已入库片段只读，可删除</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </el-dialog>

    <!-- 新增片段弹窗 -->
    <el-dialog v-model="addVisible" title="新增片段" width="560px">
      <el-form label-width="70px">
        <el-form-item label="标题">
          <el-input v-model="addForm.title" placeholder="片段标题（可选）" />
        </el-form-item>
        <el-form-item label="内容" required>
          <el-input v-model="addForm.content" type="textarea" :rows="8" placeholder="片段内容（支持 Markdown）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="adding" @click="doAddSegment">添加</el-button>
      </template>
    </el-dialog>

    <!-- 驳回原因弹窗 -->
    <el-dialog v-model="rejectVisible" title="审核驳回" width="480px">
      <el-input v-model="rejectReason" type="textarea" :rows="4" placeholder="请输入驳回原因" />
      <template #footer>
        <el-button @click="rejectVisible = false">取消</el-button>
        <el-button type="danger" :loading="approving" @click="doApprove(0, rejectReason)">确认驳回</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { listProcessTasks } from '@/api/process'
import {
  getCutOverview,
  getCutSegment,
  updateCutSegment,
  deleteCutSegment,
  reSplitSegments,
  approveCut,
  addCutSegment,
  embedCutSegment,
} from '@/api/cut'
import type { CutOverviewItem, CutSegmentResp } from '@/types/cut'
import type { ProcessTaskResp } from '@/types/process'

const tasks = ref<ProcessTaskResp[]>([])
const fileLoading = ref(false)
const filterKeyword = ref('')
const filterStatus = ref('')

const detailVisible = ref(false)
const currentTask = ref<ProcessTaskResp | null>(null)
const docId = ref('')

const overview = ref<CutOverviewItem[]>([])
const overviewLoading = ref(false)
const activeSegmentId = ref('')

const segment = ref<CutSegmentResp | null>(null)
const segmentLoading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const reSplitting = ref(false)
const approving = ref(false)
const embedding = ref(false)
const contentMode = ref<'edit' | 'preview'>('edit')
const form = reactive<{ content: string; abstract: string }>({
  content: '',
  abstract: '',
})

const addVisible = ref(false)
const adding = ref(false)
const addForm = reactive<{ title: string; content: string }>({
  title: '',
  content: '',
})

const rejectVisible = ref(false)
const rejectReason = ref('')

/** 已入库任务：片段只读（可删除） */
const isReadonly = computed(() => currentTask.value?.status === 'imported')
const detailTitle = computed(() => `切分审核：${currentTask.value?.task_name || ''}`)

function statusLabel(s?: string | null): string {
  return {
    pending: '待处理', processing: '处理中', done: '待审核', failed: '失败', stopped: '已停止',
    pending_review: '待审核', imported: '已入库', rejected: '已驳回',
  }[s || ''] || s || '-'
}

function statusTagType(s?: string | null) {
  const tag: Record<string, 'info' | 'primary' | 'success' | 'danger' | 'warning'> = {
    pending: 'info', processing: 'primary', done: 'warning', failed: 'danger', stopped: 'info',
    pending_review: 'warning', imported: 'success', rejected: 'danger',
  }
  return tag[s || ''] || 'info'
}

function formatTime(t?: string | null): string {
  if (!t) return '-'
  return t.replace('T', ' ').slice(0, 16)
}

async function loadTasks() {
  fileLoading.value = true
  try {
    const res = await listProcessTasks({ page: 1, page_size: 100, task_type: 'cut' })
    let items = res.items || []
    // 筛选：待审核(done)/已入库(imported)/已驳回(rejected)
    items = items.filter((t) => ['processing', 'done', 'imported', 'rejected', 'failed', 'stopped'].includes(t.status))
    if (filterStatus.value) {
      items = items.filter((t) => t.status === filterStatus.value)
    }
    if (filterKeyword.value.trim()) {
      const kw = filterKeyword.value.trim()
      items = items.filter((t) => (t.task_name || '').includes(kw) || (t.file_name || '').includes(kw))
    }
    tasks.value = items
  } finally {
    fileLoading.value = false
  }
}

async function openTaskDetail(task: ProcessTaskResp) {
  currentTask.value = task
  docId.value = task.file_id || ''
  detailVisible.value = true
  activeSegmentId.value = ''
  segment.value = null
  overview.value = []
  contentMode.value = 'edit'
  await loadOverview()
}

async function loadOverview() {
  if (!docId.value) return
  overviewLoading.value = true
  try {
    const list = await getCutOverview(docId.value)
    overview.value = list
    if (list.length) {
      selectSegment(list[0].segments_id)
    } else {
      segment.value = null
    }
  } finally {
    overviewLoading.value = false
  }
}

async function selectSegment(segmentsId: string) {
  activeSegmentId.value = segmentsId
  await loadSegment(segmentsId)
}

async function loadSegment(segmentsId: string) {
  if (!docId.value) return
  segmentLoading.value = true
  try {
    const resp = await getCutSegment(docId.value, segmentsId)
    segment.value = resp
    form.content = resp.segments_content ?? ''
    form.abstract = resp.abstract ?? ''
  } finally {
    segmentLoading.value = false
  }
}

async function saveSegment() {
  if (!docId.value || !segment.value || isReadonly.value) return
  saving.value = true
  try {
    const resp = await updateCutSegment(docId.value, segment.value.segments_id, {
      content: form.content,
      abstract: form.abstract,
    })
    segment.value = resp
    form.content = resp.segments_content ?? ''
    form.abstract = resp.abstract ?? ''
    ElMessage.success('片段已保存')
  } finally {
    saving.value = false
  }
}

async function removeSegment() {
  if (!docId.value || !segment.value) return
  try {
    await ElMessageBox.confirm('确认删除该片段吗？删除后不可恢复。', '删除片段', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
  } catch { return }
  deleting.value = true
  try {
    await deleteCutSegment(docId.value, segment.value.segments_id)
    ElMessage.success('片段已删除')
    activeSegmentId.value = ''
    segment.value = null
    await loadOverview()
  } finally {
    deleting.value = false
  }
}

async function reSplit() {
  if (!docId.value) return
  reSplitting.value = true
  try {
    await reSplitSegments(docId.value)
    ElMessage.success('已重新切分')
    await loadOverview()
  } finally {
    reSplitting.value = false
  }
}

function approve(audit: 0 | 1) {
  if (audit === 0) {
    rejectReason.value = ''
    rejectVisible.value = true
    return
  }
  doApprove(1, '')
}

async function doApprove(audit: 0 | 1, reason: string) {
  if (!docId.value) return
  if (audit === 0 && !reason.trim()) {
    ElMessage.warning('请填写驳回原因')
    return
  }
  approving.value = true
  try {
    await approveCut(docId.value, { audit, reason })
    ElMessage.success(audit === 1 ? '审核已通过' : '已驳回')
    rejectVisible.value = false
    // 刷新任务列表 + 详情状态
    await loadTasks()
    if (currentTask.value) {
      const updated = tasks.value.find((t) => t.task_id === currentTask.value?.task_id)
      if (updated) currentTask.value = updated
    }
  } finally {
    approving.value = false
  }
}

/** 简易 Markdown 渲染（标题/加粗/列表/代码块/换行） */
function renderMd(text: string): string {
  if (!text) return ''
  let html = String(text)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  html = html.replace(/```([\s\S]*?)```/g, '<pre class="md-code">$1</pre>')
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  html = html.replace(/^### (.*)$/gm, '<h4>$1</h4>')
  html = html.replace(/^## (.*)$/gm, '<h3>$1</h3>')
  html = html.replace(/^# (.*)$/gm, '<h2>$1</h2>')
  html = html.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
  html = html.replace(/^- (.*)$/gm, '<li>$1</li>')
  html = html.replace(/\n/g, '<br/>')
  return html
}

function openAddSegment() {
  if (!docId.value) return
  addForm.title = ''
  addForm.content = ''
  addVisible.value = true
}

async function doAddSegment() {
  if (!addForm.content.trim()) {
    ElMessage.warning('请输入片段内容')
    return
  }
  adding.value = true
  try {
    await addCutSegment(docId.value, { content: addForm.content, title: addForm.title || null })
    ElMessage.success('片段已添加')
    addVisible.value = false
    await loadOverview()
  } finally {
    adding.value = false
  }
}

async function embedCurrentSegment() {
  if (!docId.value || !activeSegmentId.value || isReadonly.value) return
  embedding.value = true
  try {
    await embedCutSegment(docId.value, activeSegmentId.value)
    ElMessage.success('已写入 Milvus')
  } finally {
    embedding.value = false
  }
}

onMounted(loadTasks)
</script>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}
.detail-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}
.task-meta {
  display: flex;
  align-items: center;
  gap: 10px;
}
.meta-name {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
}
.reject-reason {
  font-size: 12px;
  color: #f56c6c;
}
.review-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.split-body {
  display: flex;
  gap: 12px;
}
.overview-panel {
  width: 300px;
  flex-shrink: 0;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 10px;
}
.panel-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 8px;
}
.overview-list {
  max-height: 60vh;
  overflow-y: auto;
}
.overview-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 8px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
}
.overview-item:hover {
  background: #ecf5ff;
}
.overview-item.active {
  background: #d9ecff;
}
.overview-sort {
  color: #909399;
  flex-shrink: 0;
  font-size: 12px;
}
.overview-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #303133;
}
.editor-panel {
  flex: 1;
  min-width: 0;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 12px;
}
.editor-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
  flex-wrap: wrap;
}
.readonly-hint {
  font-size: 12px;
  color: #909399;
}
.mb-8 {
  margin-bottom: 8px;
}
.md-preview {
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  padding: 12px;
  min-height: 200px;
  background: #fafbfc;
  font-size: 13px;
  line-height: 1.8;
  color: #303133;
  overflow-y: auto;
}
.md-preview h2, .md-preview h3, .md-preview h4 {
  margin: 8px 0 4px;
}
.md-preview .md-code {
  background: #f0f0f0;
  border-radius: 4px;
  padding: 8px;
  font-family: monospace;
  font-size: 12px;
  white-space: pre-wrap;
}
.md-preview code {
  background: #f0f0f0;
  border-radius: 3px;
  padding: 1px 4px;
  font-size: 12px;
}
.md-preview li {
  margin-left: 16px;
}
</style>
