<template>
  <div class="page-container">
    <PageHeader title="抽取审核" />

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

      <el-table :data="tasks" v-loading="taskLoading" border>
        <el-table-column prop="task_name" label="任务名称" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.task_name || '-' }}</template>
        </el-table-column>
        <el-table-column prop="file_name" label="文件名" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.file_name || row.file_id }}</template>
        </el-table-column>
        <el-table-column label="消歧项" min-width="140" show-overflow-tooltip>
          <template #default="{ row }">{{ row.disambiguation || '-' }}</template>
        </el-table-column>
        <el-table-column label="审核状态" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="160">
          <template #default="{ row }">{{ formatTime(row.create_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" align="center">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click="openTaskDetail(row)">进入审核</el-button>
          </template>
        </el-table-column>
        <template #empty><EmptyState description="暂无抽取任务" /></template>
      </el-table>
    </div>

    <!-- 任务详情弹窗 -->
    <el-dialog v-model="detailVisible" :title="detailTitle" width="94%" top="3vh" class="extract-detail-dialog" destroy-on-close>
      <div v-if="currentTask" class="detail-body">
        <!-- 顶部：任务信息 + 整体审核 -->
        <div class="detail-toolbar">
          <div class="task-meta">
            <span class="meta-name">{{ currentTask.task_name }}</span>
            <el-tag :type="statusTagType(currentTask.status)" size="small">{{ statusLabel(currentTask.status) }}</el-tag>
            <el-tag v-if="currentTask.disambiguation" size="small" type="info">消歧项：{{ currentTask.disambiguation }}</el-tag>
            <span v-if="currentTask.status === 'rejected' && currentTask.error_msg" class="reject-reason">驳回理由：{{ currentTask.error_msg }}</span>
          </div>
          <div class="review-actions">
            <el-button type="success" size="small" :loading="approving" :disabled="currentTask.status === 'imported'" @click="approve(1)">审核通过</el-button>
            <el-button type="danger" size="small" :loading="approving" @click="approve(0)">审核驳回</el-button>
          </div>
        </div>

        <!-- 概览区：摘要 + 统计 -->
        <div class="overview-grid">
          <div class="overview-card">
            <div class="ov-title">文件摘要</div>
            <div class="ov-abstract">{{ currentTask.summary || '暂无摘要' }}</div>
          </div>
          <div class="overview-stats">
            <div class="stat-item"><div class="stat-num">{{ stats.entities }}</div><div class="stat-label">实体</div></div>
            <div class="stat-item"><div class="stat-num">{{ stats.relations }}</div><div class="stat-label">关系</div></div>
            <div class="stat-item"><div class="stat-num" :class="{ 'stat-danger': stats.conflicts > 0 }">{{ stats.conflicts }}</div><div class="stat-label">冲突</div></div>
          </div>
        </div>

        <!-- 主体：Tab 分区 -->
        <el-tabs v-model="activeTab" class="detail-tabs">
          <!-- 实体：分类型 -->
          <el-tab-pane name="entities" label="实体">
            <div class="entity-layout">
              <div class="entity-list-panel">
                <div class="panel-title">实体列表（按类型分组）</div>
                <el-input v-model="entityFilter" size="small" placeholder="搜索实体" clearable class="mb-8" />
                <div class="entity-groups">
                  <div v-for="group in groupedEntities" :key="group.tag" class="entity-group">
                    <div class="group-head">{{ group.tag || '未分类' }} <span class="group-count">{{ group.items.length }}</span></div>
                    <div
                      v-for="item in group.items"
                      :key="item.entity_id"
                      class="entity-row"
                      :class="{ active: item.entity_id === activeEntityId, conflict: item.conflict_status === 'conflict' }"
                      @click="selectEntity(item)"
                    >
                      <span class="entity-name">{{ item.entity_name }}</span>
                      <el-tag v-if="item.conflict_status === 'conflict'" size="small" type="danger">冲突</el-tag>
                    </div>
                  </div>
                  <EmptyState v-if="!groupedEntities.length" description="暂无实体" :image-size="50" />
                </div>
              </div>
              <div class="entity-detail-panel">
                <EmptyState v-if="!activeEntity" description="点击左侧实体查看详情" :image-size="50" />
                <div v-else class="entity-detail">
                  <div class="detail-name">{{ activeEntity.name }}
                    <el-tag v-if="activeEntity.conflict_status === 'conflict'" size="small" type="danger">冲突</el-tag>
                  </div>
                  <div class="detail-meta">
                    <el-tag v-if="activeEntity.tag" size="small" type="info">{{ activeEntity.tag }}</el-tag>
                    <el-tag v-if="activeEntity.disambiguation" size="small" type="warning">消歧项：{{ activeEntity.disambiguation }}</el-tag>
                  </div>

                  <!-- 属性表单 -->
                  <div class="sub-title">属性</div>
                  <el-table :data="activeEntity.attributes || []" border size="small">
                    <el-table-column prop="name" label="属性名" min-width="100" />
                    <el-table-column prop="value" label="属性值" min-width="160" show-overflow-tooltip />
                  </el-table>
                  <EmptyState v-if="!(activeEntity.attributes || []).length" description="暂无属性" :image-size="40" />

                  <!-- 该实体关系拓扑 -->
                  <div class="sub-title">关系拓扑（可编辑）</div>
                  <div ref="entityGraphRef" class="graph-canvas"></div>
                  <EmptyState v-if="!entityRelCount" description="该实体暂无关系" :image-size="40" />

                  <!-- 冲突裁决 -->
                  <div v-if="activeEntity.conflict_status === 'conflict'" class="conflict-actions">
                    <div class="conflict-tip">与已有实体「{{ activeEntity.conflict_with }}」冲突</div>
                    <el-button type="primary" size="small" :loading="resolving" @click="resolveEntity('merge')">融合到已有实体</el-button>
                    <el-button type="danger" size="small" :loading="resolving" @click="resolveEntity('delete')">删除该冲突实体</el-button>
                  </div>
                </div>
              </div>
            </div>
          </el-tab-pane>

          <!-- 关系：全任务拓扑图 -->
          <el-tab-pane name="relations" label="关系">
            <div class="relation-layout">
              <div class="panel-title">全任务实体关系图（可编辑）</div>
              <div ref="allGraphRef" class="graph-canvas graph-large"></div>
              <div class="relation-table mt-16">
                <div class="panel-title">关系列表</div>
                <el-table :data="relations" border size="small" v-loading="relationLoading">
                  <el-table-column prop="relation_from_name" label="源实体" min-width="120" />
                  <el-table-column prop="relation_name" label="关系" min-width="120" />
                  <el-table-column prop="relation_to_name" label="目标实体" min-width="120" />
                  <el-table-column label="操作" width="80" align="center">
                    <template #default="{ row }">
                      <el-button link type="danger" size="small" @click="removeRelation(row)">删除</el-button>
                    </template>
                  </el-table-column>
                </el-table>
              </div>
            </div>
          </el-tab-pane>

          <!-- 冲突 -->
          <el-tab-pane name="conflicts" label="冲突">
            <div class="panel-title">冲突实体（消歧项 + 实体名称判断）</div>
            <el-table :data="conflicts" border size="small" v-loading="conflictLoading">
              <el-table-column prop="entity_name" label="抽取实体" min-width="140" />
              <el-table-column prop="disambiguation" label="消歧项" min-width="140" />
              <el-table-column prop="conflict_with" label="已有实体" min-width="140" />
              <el-table-column label="操作" width="180" align="center">
                <template #default="{ row }">
                  <el-button type="primary" link size="small" @click="resolveConflictRow(row, 'merge')">融合</el-button>
                  <el-button type="danger" link size="small" @click="resolveConflictRow(row, 'delete')">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
            <EmptyState v-if="!conflicts.length && !conflictLoading" description="暂无冲突实体" :image-size="50" />
          </el-tab-pane>
        </el-tabs>
      </div>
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
import { ref, reactive, computed, onMounted, nextTick, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { Network, type Node as VisNode, type Edge as VisEdge, type Options as VisOptions } from 'vis-network/standalone'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { listProcessTasks } from '@/api/process'
import { listEntities, getEntityDetail, listRelations, deleteRelation, getConflictsV2, resolveConflict, approveExtraction } from '@/api/extraction'
import type { ProcessTaskResp } from '@/types/process'
import type { EntityItem, EntityDetailResp, RelationItem } from '@/types/extraction'

const tasks = ref<ProcessTaskResp[]>([])
const taskLoading = ref(false)
const filterKeyword = ref('')
const filterStatus = ref('')

const detailVisible = ref(false)
const currentTask = ref<ProcessTaskResp | null>(null)
const docId = ref('')
const activeTab = ref('entities')

const stats = reactive<{ entities: number; relations: number; conflicts: number }>({ entities: 0, relations: 0, conflicts: 0 })

const entityFilter = ref('')
const entities = ref<EntityItem[]>([])
const entityLoading = ref(false)
const activeEntityId = ref('')
const activeEntity = ref<EntityDetailResp | null>(null)
const entityRelCount = ref(0)
const resolving = ref(false)

const relations = ref<RelationItem[]>([])
const relationLoading = ref(false)

const conflicts = ref<{ entity_id: string; entity_name: string; disambiguation?: string | null; conflict_with?: string | null }[]>([])
const conflictLoading = ref(false)

const approving = ref(false)
const rejectVisible = ref(false)
const rejectReason = ref('')

const entityGraphRef = ref<HTMLDivElement>()
const allGraphRef = ref<HTMLDivElement>()
let entityNetwork: Network | null = null
let allNetwork: Network | null = null

const isReadonly = computed(() => currentTask.value?.status === 'imported')
const detailTitle = computed(() => `抽取审核：${currentTask.value?.task_name || ''}`)

const groupedEntities = computed(() => {
  const kw = entityFilter.value.trim()
  const items = entities.value.filter((e) => !kw || (e.entity_name || '').includes(kw) || (e.tag || '').includes(kw))
  const map = new Map<string, EntityItem[]>()
  for (const e of items) {
    const key = e.tag || '未分类'
    if (!map.has(key)) map.set(key, [])
    map.get(key)!.push(e)
  }
  return [...map.entries()].map(([tag, items]) => ({ tag, items }))
})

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
  taskLoading.value = true
  try {
    const res = await listProcessTasks({ page: 1, page_size: 100, task_type: 'extract' })
    let items = res.items || []
    items = items.filter((t) => ['done', 'imported', 'rejected'].includes(t.status))
    if (filterStatus.value) items = items.filter((t) => t.status === filterStatus.value)
    if (filterKeyword.value.trim()) {
      const kw = filterKeyword.value.trim()
      items = items.filter((t) => (t.task_name || '').includes(kw) || (t.file_name || '').includes(kw))
    }
    tasks.value = items
  } finally {
    taskLoading.value = false
  }
}

async function openTaskDetail(task: ProcessTaskResp) {
  currentTask.value = task
  docId.value = task.file_id || ''
  detailVisible.value = true
  activeTab.value = 'entities'
  activeEntity.value = null
  activeEntityId.value = ''
  entities.value = []
  relations.value = []
  conflicts.value = []
  stats.entities = stats.relations = stats.conflicts = 0
  await Promise.all([loadEntities(), loadRelations(), loadConflicts()])
}

async function loadEntities() {
  if (!docId.value) return
  entityLoading.value = true
  try {
    const res = await listEntities(docId.value, 1, 100)
    entities.value = res.items || []
    stats.entities = res.total || entities.value.length
    if (entities.value.length) selectEntity(entities.value[0])
  } finally {
    entityLoading.value = false
  }
}

async function selectEntity(item: EntityItem) {
  activeEntityId.value = item.entity_id
  activeEntity.value = null
  try {
    const detail = await getEntityDetail(docId.value, item.entity_id)
    activeEntity.value = detail
    await renderEntityGraph(detail)
  } catch { /* 已提示 */ }
}

async function renderEntityGraph(detail: EntityDetailResp) {
  entityNetwork?.destroy()
  entityNetwork = null
  entityRelCount.value = 0
  const rels = (detail.relations || []) as RelationItem[]
  if (!rels.length) return
  entityRelCount.value = rels.length
  await nextTick()
  if (!entityGraphRef.value) return
  const nodes: VisNode[] = []
  const edges: VisEdge[] = []
  const nodeMap = new Map<string, string>()
  const selfId = detail.entity_id || detail.name
  nodeMap.set(selfId, selfId)
  nodes.push({ id: selfId, label: detail.name || '实体', color: '#4176e6', font: { color: '#fff' } })
  rels.forEach((r) => {
    const from = r.relation_from_name || r.relation_from || '未知'
    const to = r.relation_to_name || r.relation_to || '未知'
    if (!nodeMap.has(from)) { nodeMap.set(from, from); nodes.push({ id: from, label: from, color: '#92b3f0' }) }
    if (!nodeMap.has(to)) { nodeMap.set(to, to); nodes.push({ id: to, label: to, color: '#92b3f0' }) }
    edges.push({ from: from, to: to, label: r.relation_name || r.relation_type || '', arrows: 'to' })
  })
  const options: VisOptions = { physics: false, edges: { smooth: true }, interaction: { dragNodes: true } }
  entityNetwork = new Network(entityGraphRef.value, { nodes, edges }, options)
}

async function loadRelations() {
  if (!docId.value) return
  relationLoading.value = true
  try {
    const res = await listRelations(docId.value, 1, 100)
    relations.value = res.items || []
    stats.relations = res.total || relations.value.length
    await renderAllGraph()
  } finally {
    relationLoading.value = false
  }
}

async function renderAllGraph() {
  allNetwork?.destroy()
  allNetwork = null
  await nextTick()
  if (!allGraphRef.value) return
  const nodes: VisNode[] = []
  const edges: VisEdge[] = []
  const nodeMap = new Map<string, boolean>()
  relations.value.forEach((r) => {
    const from = r.relation_from_name || r.relation_from || '未知'
    const to = r.relation_to_name || r.relation_to || '未知'
    if (!nodeMap.has(from)) { nodeMap.set(from, true); nodes.push({ id: from, label: from, color: '#92b3f0' }) }
    if (!nodeMap.has(to)) { nodeMap.set(to, true); nodes.push({ id: to, label: to, color: '#92b3f0' }) }
    edges.push({ from, to, label: r.relation_name || r.relation_type || '', arrows: 'to' })
  })
  const options: VisOptions = { physics: { enabled: true }, edges: { smooth: true }, interaction: { dragNodes: true } }
  allNetwork = new Network(allGraphRef.value, { nodes, edges }, options)
}

async function removeRelation(row: RelationItem) {
  try {
    await ElMessageBox.confirm('确认删除该关系吗？', '删除关系', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch { return }
  try {
    await deleteRelation(docId.value, row.relation_id)
    ElMessage.success('关系已删除')
    await loadRelations()
    if (activeEntity.value) await renderEntityGraph(activeEntity.value)
  } catch { /* 已提示 */ }
}

async function loadConflicts() {
  if (!docId.value) return
  conflictLoading.value = true
  try {
    const res = await getConflictsV2(docId.value)
    conflicts.value = res || []
    stats.conflicts = conflicts.value.length
  } finally {
    conflictLoading.value = false
  }
}

async function resolveEntity(action: 'merge' | 'delete') {
  if (!docId.value || !activeEntity.value) return
  resolving.value = true
  try {
    await resolveConflict(docId.value, activeEntity.value.entity_id, action)
    ElMessage.success(action === 'merge' ? '已融合到已有实体' : '已删除冲突实体')
    await Promise.all([loadEntities(), loadConflicts()])
    await loadRelations()
  } finally {
    resolving.value = false
  }
}

async function resolveConflictRow(row: { entity_id: string }, action: 'merge' | 'delete') {
  try {
    await resolveConflict(docId.value, row.entity_id, action)
    ElMessage.success(action === 'merge' ? '已融合' : '已删除')
    await Promise.all([loadEntities(), loadConflicts()])
    await loadRelations()
  } catch { /* 已提示 */ }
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
    await approveExtraction(docId.value, { audit, reason })
    ElMessage.success(audit === 1 ? '审核已通过' : '已驳回')
    rejectVisible.value = false
    await loadTasks()
    if (currentTask.value) {
      const updated = tasks.value.find((t) => t.task_id === currentTask.value?.task_id)
      if (updated) currentTask.value = updated
    }
  } finally {
    approving.value = false
  }
}

onBeforeUnmount(() => {
  entityNetwork?.destroy()
  allNetwork?.destroy()
})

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
  flex-wrap: wrap;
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
.overview-grid {
  display: flex;
  gap: 12px;
  margin-bottom: 12px;
}
.overview-card {
  flex: 1;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 12px;
}
.ov-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 6px;
}
.ov-abstract {
  font-size: 13px;
  color: #606266;
  line-height: 1.7;
  max-height: 80px;
  overflow-y: auto;
}
.overview-stats {
  display: flex;
  gap: 12px;
  align-items: center;
}
.stat-item {
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 12px 20px;
  text-align: center;
}
.stat-num {
  font-size: 22px;
  font-weight: 600;
  color: #4176e6;
}
.stat-num.stat-danger {
  color: #e5484d;
}
.stat-label {
  font-size: 12px;
  color: #909399;
}
.detail-tabs {
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 12px;
}
.entity-layout {
  display: flex;
  gap: 12px;
}
.entity-list-panel {
  width: 280px;
  flex-shrink: 0;
}
.panel-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 8px;
}
.entity-groups {
  max-height: 55vh;
  overflow-y: auto;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 8px;
}
.entity-group {
  margin-bottom: 6px;
}
.group-head {
  font-size: 12px;
  font-weight: 600;
  color: #4176e6;
  padding: 4px 0;
}
.group-count {
  color: #909399;
  font-weight: normal;
}
.entity-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 5px 8px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
}
.entity-row:hover {
  background: #ecf5ff;
}
.entity-row.active {
  background: #d9ecff;
}
.entity-row.conflict {
  background: #fdf0f0;
}
.entity-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.entity-detail-panel {
  flex: 1;
  min-width: 0;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 12px;
}
.detail-name {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 6px;
}
.detail-meta {
  display: flex;
  gap: 6px;
  margin-bottom: 10px;
}
.sub-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  margin: 12px 0 6px;
}
.graph-canvas {
  width: 100%;
  height: 260px;
  border: 1px solid #ebeef5;
  border-radius: 6px;
}
.graph-large {
  height: 380px;
}
.conflict-actions {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.conflict-tip {
  font-size: 12px;
  color: #e5484d;
}
.relation-layout {
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 12px;
}
.mb-8 {
  margin-bottom: 8px;
}
.mt-16 {
  margin-top: 16px;
}
</style>
