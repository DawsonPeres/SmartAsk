<template>
  <div class="page-container">
    <PageHeader title="切分审核" />

    <!-- 顶部工具栏：任务选择 + 操作按钮 -->
    <div class="page-card toolbar flex-between mb-16">
      <el-select
        v-model="selectedTaskId"
        filterable
        clearable
        placeholder="请选择切分任务"
        style="width: 380px"
        :loading="fileLoading"
        @change="onTaskChange"
      >
        <el-option v-for="t in tasks" :key="t.task_id" :value="t.task_id" :label="`${t.task_name || t.file_name || t.file_id}`" />
      </el-select>
      <div class="toolbar-actions">
        <el-button :icon="Refresh" :loading="reSplitting" @click="reSplit">重新切分</el-button>
        <el-button type="success" :loading="approving" @click="approve(1)">审核通过</el-button>
        <el-button type="danger" :loading="approving" @click="approve(0)">审核驳回</el-button>
      </div>
    </div>

    <!-- 主体：左概览 + 右编辑 -->
    <div class="split-body">
      <div class="page-card overview-panel">
        <div class="flex-between mb-16">
          <h3 class="panel-title">片段概览</h3>
          <div>
            <el-button size="small" type="primary" :disabled="!docId" @click="openAddSegment">新增片段</el-button>
            <span class="text-secondary ml-8">{{ overview.length }} 个片段</span>
          </div>
        </div>
        <div v-loading="overviewLoading" class="overview-list">
          <EmptyState v-if="!docId" description="请先选择文件" :image-size="60" />
          <EmptyState v-else-if="!overview.length && !overviewLoading" description="暂无切分片段" :image-size="60" />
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
        </div>
      </div>

      <div class="page-card editor-panel">
        <div class="flex-between mb-16">
          <h3 class="panel-title">片段编辑</h3>
          <span v-if="segment" class="text-secondary">页码：{{ segment.page ?? '-' }}</span>
        </div>

        <EmptyState v-if="!docId" description="请先选择文件" :image-size="60" />
        <EmptyState v-else-if="!segment && !segmentLoading" description="暂无片段数据" :image-size="60" />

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
              <el-input v-if="contentMode === 'edit'" v-model="form.content" type="textarea" :rows="10" placeholder="片段内容（支持 Markdown）" />
              <div v-else class="md-preview" v-html="renderMd(form.content)" />
            </el-form-item>
            <el-form-item label="摘要">
              <el-input v-model="form.abstract" type="textarea" :rows="3" placeholder="片段摘要" />
            </el-form-item>
          </el-form>

          <div class="editor-actions">
            <el-button type="primary" :loading="saving" @click="saveSegment">保存修改</el-button>
            <el-button type="danger" plain :loading="deleting" @click="removeSegment">删除片段</el-button>
            <el-button :loading="embedding" @click="embedCurrentSegment">存入 Milvus</el-button>
            <div class="flex-1" />
            <el-button type="success" :loading="approving" @click="approve(1)">审核通过</el-button>
            <el-button type="danger" :loading="approving" @click="approve(0)">审核驳回</el-button>
          </div>
        </div>
      </div>
    </div>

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
import { ref, reactive, watch, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Plus } from '@element-plus/icons-vue'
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

const route = useRoute()

const tasks = ref<ProcessTaskResp[]>([])
const fileLoading = ref(false)
const selectedTaskId = ref('')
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

async function loadFiles() {
  fileLoading.value = true
  try {
    // 加载切分任务（切分完成/待审核/已审核的文件）
    const res = await listProcessTasks({ page: 1, page_size: 100, task_type: 'cut' })
    tasks.value = (res.items || []).filter((t) => t.status === 'done' || t.status === 'imported' || t.status === 'rejected')
    // 支持从处理任务页跳转：query 携带 doc_id 时自动选中对应任务
    const qid = typeof route.query.doc_id === 'string' ? route.query.doc_id : undefined
    if (qid) {
      const match = tasks.value.find((t) => t.file_id === qid)
      if (match) {
        selectedTaskId.value = match.task_id
        docId.value = qid
      }
    }
  } finally {
    fileLoading.value = false
  }
}

function onTaskChange(taskId: string | null) {
  const task = tasks.value.find((t) => t.task_id === taskId)
  docId.value = task ? (task.file_id || '') : ''
}
watch(docId, () => {
  activeSegmentId.value = ''
  segment.value = null
  overview.value = []
  if (docId.value) loadOverview()
})

async function loadOverview() {
  if (!docId.value) {
    overview.value = []
    return
  }
  overviewLoading.value = true
  try {
    const list = await getCutOverview(docId.value)
    overview.value = list
    if (!list.length) {
      segment.value = null
      activeSegmentId.value = ''
      return
    }
    // 保持当前选中片段；不存在则回落到第一个片段
    const keep = list.find((i) => i.segments_id === activeSegmentId.value)
    if (keep) {
      loadSegment(keep.segments_id)
    } else {
      selectSegment(list[0].segments_id)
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
  if (!docId.value || !segment.value) return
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
    await ElMessageBox.confirm('确定删除该片段吗？删除后不可恢复。', '删除片段', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  deleting.value = true
  try {
    await deleteCutSegment(docId.value, segment.value.segments_id)
    ElMessage.success('片段已删除')
    activeSegmentId.value = ''
    await loadOverview()
  } finally {
    deleting.value = false
  }
}

async function reSplit() {
  if (!docId.value) return
  try {
    await ElMessageBox.confirm('重新切分将覆盖当前切分结果，确定继续？', '重新切分', {
      type: 'warning',
      confirmButtonText: '重新切分',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  reSplitting.value = true
  try {
    await reSplitSegments(docId.value)
    ElMessage.success('重新切分完成')
    activeSegmentId.value = ''
    await loadOverview()
  } finally {
    reSplitting.value = false
  }
}

function approve(audit: 0 | 1) {
  if (!docId.value) return
  if (audit === 1) {
    ElMessageBox.confirm('确定审核通过当前文件的切分结果吗？', '审核通过', {
      type: 'success',
      confirmButtonText: '通过',
      cancelButtonText: '取消',
    })
      .then(() => doApprove(1, ''))
      .catch(() => {})
  } else {
    rejectReason.value = ''
    rejectVisible.value = true
  }
}

async function doApprove(audit: 0 | 1, reason: string) {
  if (!docId.value) return
  approving.value = true
  try {
    await approveCut(docId.value, { audit, reason })
    ElMessage.success(audit === 1 ? '审核已通过' : '已驳回')
    rejectVisible.value = false
    rejectReason.value = ''
    await loadOverview()
  } finally {
    approving.value = false
  }
}

/** 简易 Markdown 渲染（标题/加粗/列表/代码块/换行），避免引入额外依赖 */
function renderMd(text: string): string {
  if (!text) return ''
  let html = String(text)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  // 代码块
  html = html.replace(/```([\s\S]*?)```/g, '<pre class="md-code">$1</pre>')
  // 行内代码
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  // 标题
  html = html.replace(/^### (.*)$/gm, '<h4>$1</h4>')
  html = html.replace(/^## (.*)$/gm, '<h3>$1</h3>')
  html = html.replace(/^# (.*)$/gm, '<h2>$1</h2>')
  // 加粗
  html = html.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
  // 列表
  html = html.replace(/^- (.*)$/gm, '<li>$1</li>')
  // 换行
  html = html.replace(/\n/g, '<br/>')
  return html
}

function openAddSegment() {
  if (!docId.value) {
    ElMessage.warning('请先选择任务')
    return
  }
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
  if (!docId.value || !activeSegmentId.value) {
    ElMessage.warning('请先选择片段')
    return
  }
  embedding.value = true
  try {
    await embedCutSegment(docId.value, activeSegmentId.value)
    ElMessage.success('已写入 Milvus')
  } finally {
    embedding.value = false
  }
}

onMounted(loadFiles)
</script>

<style scoped>
.toolbar {
  gap: 12px;
  flex-wrap: wrap;
}
.toolbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.split-body {
  display: flex;
  align-items: flex-start;
  gap: 16px;
}
.overview-panel {
  width: 300px;
  flex-shrink: 0;
}
.editor-panel {
  flex: 1;
  min-width: 0;
}
.panel-title {
  margin: 0;
  font-size: 16px;
  color: #303133;
}
.overview-list {
  max-height: 640px;
  overflow-y: auto;
}
.overview-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  border: 1px solid transparent;
}
.overview-item:hover {
  background: #f5f7fa;
}
.overview-item.active {
  background: #ecf5ff;
  border-color: #b3d8ff;
}
.overview-sort {
  font-size: 12px;
  color: #909399;
  flex-shrink: 0;
}
.overview-title {
  font-size: 13px;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.editor-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
}
.flex-1 {
  flex: 1;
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
.mb-8 {
  margin-bottom: 8px;
}
.ml-8 {
  margin-left: 8px;
}
</style>
