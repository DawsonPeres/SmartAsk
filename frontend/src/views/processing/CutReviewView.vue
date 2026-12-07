<template>
  <div class="page-container">
    <PageHeader title="切分审核" />

    <!-- 顶部工具栏：文件选择 + 操作按钮 -->
    <div class="page-card toolbar flex-between mb-16">
      <el-select
        v-model="docId"
        filterable
        clearable
        placeholder="请选择待审核文件"
        style="width: 340px"
        :loading="fileLoading"
        @change="onDocChange"
      >
        <el-option v-for="f in files" :key="f.file_id" :value="f.file_id" :label="f.file_name" />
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
          <span class="text-secondary">{{ overview.length }} 个片段</span>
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
              <el-input v-model="form.content" type="textarea" :rows="10" placeholder="片段内容" />
            </el-form-item>
            <el-form-item label="摘要">
              <el-input v-model="form.abstract" type="textarea" :rows="3" placeholder="片段摘要" />
            </el-form-item>
            <el-form-item label="关键词">
              <el-select
                v-model="form.keywords"
                multiple
                filterable
                allow-create
                placeholder="输入关键词后回车添加"
                style="width: 100%"
              />
            </el-form-item>
          </el-form>

          <div class="editor-actions">
            <el-button type="primary" :loading="saving" @click="saveSegment">保存修改</el-button>
            <el-button type="danger" plain :loading="deleting" @click="removeSegment">删除片段</el-button>
            <div class="flex-1" />
            <el-button type="success" :loading="approving" @click="approve(1)">审核通过</el-button>
            <el-button type="danger" :loading="approving" @click="approve(0)">审核驳回</el-button>
          </div>
        </div>
      </div>
    </div>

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
import { Refresh } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { listFiles, getFile } from '@/api/file'
import {
  getCutOverview,
  getCutSegment,
  updateCutSegment,
  deleteCutSegment,
  reSplitSegments,
  approveCut,
} from '@/api/cut'
import type { CutOverviewItem, CutSegmentResp } from '@/types/cut'
import type { FileListResp } from '@/types/file'

const route = useRoute()

const files = ref<FileListResp[]>([])
const fileLoading = ref(false)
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
const form = reactive<{ content: string; abstract: string; keywords: string[] }>({
  content: '',
  abstract: '',
  keywords: [],
})

const rejectVisible = ref(false)
const rejectReason = ref('')

/** keyword 兼容后端返回的 string[] 与 string 两种形态 */
function toKeywordArray(value: string[] | string | null | undefined): string[] {
  if (Array.isArray(value)) return value.filter(Boolean)
  if (typeof value === 'string' && value.trim()) {
    return value
      .split(/[,，、;；\s]+/)
      .map((s) => s.trim())
      .filter(Boolean)
  }
  return []
}

async function loadFiles() {
  fileLoading.value = true
  try {
    const res = await listFiles({ page: 1, page_size: 100 })
    files.value = res.items
    // 支持从文件详情页跳转：query 携带 doc_id 时自动选中
    const qid = typeof route.query.doc_id === 'string' ? route.query.doc_id : undefined
    if (qid) {
      if (!files.value.some((f) => f.file_id === qid)) {
        try {
          const detail = await getFile(qid)
          files.value = [detail, ...files.value]
        } catch { /* 忽略：仍可手动选择 */ }
      }
      docId.value = qid
    }
  } finally {
    fileLoading.value = false
  }
}

function onDocChange(id: string | null) {
  docId.value = id ?? ''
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
    form.keywords = toKeywordArray(resp.keyword)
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
      keywords: form.keywords,
    })
    segment.value = resp
    form.keywords = toKeywordArray(resp.keyword)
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
</style>
