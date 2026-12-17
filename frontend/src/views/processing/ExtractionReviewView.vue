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
        <el-tabs v-model="activeTab" class="detail-tabs" @tab-change="onDetailTabChange">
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
                  <div class="detail-name">
                    <span>{{ activeEntity.name }}</span>
                    <el-tag v-if="activeEntity.conflict_status === 'conflict'" size="small" type="danger">冲突</el-tag>
                    <el-button type="primary" size="small" plain :loading="renamingEntity" @click="openEntityRename">编辑名称</el-button>
                    <el-button type="danger" size="small" plain :loading="deletingEntity" @click="removeEntity">删除实体</el-button>
                  </div>
                  <div class="detail-meta">
                    <el-tag v-if="activeEntity.tag" size="small" type="info">{{ activeEntity.tag }}</el-tag>
                    <el-tag v-if="activeEntity.disambiguation" size="small" type="warning">消歧项：{{ activeEntity.disambiguation }}</el-tag>
                  </div>

                  <!-- 属性表单（可编辑 + 可添加） -->
                  <div class="sub-title" style="display:flex;align-items:center;gap:8px;">
                    <span>属性</span>
                    <el-button size="small" type="primary" plain :disabled="attrEditing" @click="startEditAttrs">编辑属性</el-button>
                  </div>
                  <el-table v-if="!attrEditing" :data="activeEntity.attributes || []" border size="small">
                    <el-table-column prop="name" label="属性名" min-width="100" />
                    <el-table-column prop="value" label="属性值" min-width="160" show-overflow-tooltip />
                  </el-table>
                  <EmptyState v-if="!attrEditing && !(activeEntity.attributes || []).length" description="暂无属性" :image-size="40" />

                  <template v-else>
                    <div v-for="(row, idx) in attrDraft" :key="idx" class="attr-edit-row">
                      <el-input v-model="row.name" placeholder="属性名" size="small" style="width: 160px" />
                      <el-input v-model="row.value" placeholder="属性值" size="small" style="flex: 1" />
                      <el-button link type="danger" size="small" @click="attrDraft.splice(idx, 1)">删除</el-button>
                    </div>
                    <div class="attr-edit-actions">
                      <el-button size="small" @click="addAttrRow()">新增一行</el-button>
                      <el-select
                        v-model="attrPick"
                        size="small"
                        clearable
                        filterable
                        placeholder="从该类型属性中选择添加"
                        style="width: 220px"
                        @change="onPickAttr"
                      >
                        <el-option
                          v-for="a in typeAttributeDefs"
                          :key="a.attribute_name"
                          :value="a.attribute_name"
                          :label="a.attribute_name"
                        />
                      </el-select>
                      <div style="flex:1" />
                      <el-button size="small" @click="attrEditing = false">取消</el-button>
                      <el-button size="small" type="primary" :loading="savingAttrs" @click="saveAttrs">保存属性</el-button>
                    </div>
                  </template>

                  <!-- 该实体关系拓扑 -->
                  <div class="sub-title">关系拓扑（可编辑）</div>
                  <div ref="entityGraphRef" class="graph-canvas"></div>
                  <EmptyState v-if="!entityRelCount" description="该实体暂无关系" :image-size="40" />

                  <!-- 该实体关系列表（可编辑/删除，与关系审核同步） -->
                  <el-table v-if="activeEntityRelations.length" :data="activeEntityRelations" border size="small" class="mt-8">
                    <el-table-column prop="relation_from_name" label="源实体" min-width="110" show-overflow-tooltip />
                    <el-table-column prop="relation_name" label="关系" min-width="90" />
                    <el-table-column prop="relation_to_name" label="目标实体" min-width="110" show-overflow-tooltip />
                    <el-table-column label="操作" width="110" align="center">
                      <template #default="{ row }">
                        <el-button link type="primary" size="small" @click="openRelationEdit(row)">编辑</el-button>
                        <el-button link type="danger" size="small" @click="removeRelation(row)">删除</el-button>
                      </template>
                    </el-table-column>
                  </el-table>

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
                  <el-table-column label="操作" width="120" align="center">
                    <template #default="{ row }">
                      <el-button link type="primary" size="small" @click="openRelationEdit(row)">编辑</el-button>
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

    <!-- 编辑实体名称弹窗 -->
    <el-dialog v-model="renameVisible" title="编辑实体名称" width="460px" destroy-on-close>
      <el-form label-width="90px" @submit.prevent>
        <el-form-item label="实体名称" required>
          <el-input v-model="renameForm.name" placeholder="请输入实体名称" maxlength="255" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="renameVisible = false">取消</el-button>
        <el-button type="primary" :loading="renamingEntity" @click="submitRename">保存</el-button>
      </template>
    </el-dialog>

    <!-- 编辑关系弹窗 -->
    <el-dialog v-model="relEditVisible" title="编辑关系" width="560px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="源实体" required>
          <el-select v-model="relEditForm.from" filterable placeholder="选择源实体" style="width: 100%" @change="onRelEditFromChange">
            <el-option v-for="e in entities" :key="e.entity_id" :value="e.entity_id" :label="`${e.entity_name}（${e.tag || '未分类'}）`" />
          </el-select>
        </el-form-item>
        <el-form-item label="关系" required>
          <el-select v-model="relEditForm.relation" filterable placeholder="选择该实体类型相关的 schema 关系" style="width: 100%" @change="onRelEditRelationChange">
            <el-option v-for="r in relationOptionsForFrom" :key="r.relation_name" :value="r.relation_name" :label="`${r.relation_name}（${r.from_type || '-'} → ${r.to_type || '-'}）`" />
          </el-select>
          <div v-if="!relationOptionsForFrom.length" class="text-secondary" style="font-size:12px">该实体类型暂无相关的 schema 关系</div>
        </el-form-item>
        <el-form-item label="目标实体" required>
          <el-select v-model="relEditForm.to" filterable placeholder="选择可连接的目标实体" style="width: 100%">
            <el-option v-for="e in relationTargetOptions" :key="e.entity_id" :value="e.entity_id" :label="`${e.entity_name}（${e.tag || '未分类'}）`" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="relEditVisible = false">取消</el-button>
        <el-button type="primary" :loading="relEditSaving" @click="submitRelationEdit">保存</el-button>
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
import { ref, reactive, computed, onMounted, nextTick, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { Network, type Node as VisNode, type Edge as VisEdge, type Options as VisOptions } from 'vis-network/standalone'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { listProcessTasks } from '@/api/process'
import { listEntities, getEntityDetail, listRelations, deleteRelation, deleteEntity, getConflictsV2, resolveConflict, approveExtraction, updateEntityAttributes, updateRelation, updateEntity } from '@/api/extraction'
import { getTaskEntities, getNeo4jGraphByTask, getNeo4jEntityDetail, updateNeo4jEntity, deleteNeo4jEntity, addNeo4jRelation, deleteNeo4jRelation } from '@/api/graph'
import { getSchema } from '@/api/schema'
import type { EntityTypeResp, AttributeDef, RelationTypeResp } from '@/types/schema'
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

/* ---------- 关系拓扑图配色 & 选项（对齐 SchemaManageView 的关系拓扑图） ---------- */
const SCHEMA_PALETTE = ['#5B8FF9', '#61DDAA', '#65789B', '#F6BD16', '#7262FD', '#78D3F8', '#9661BC', '#F6903D', '#008685', '#F08BB4']
const schemaColorMap = new Map<string, string>()
function schemaColorFor(tag: string): string {
  if (!schemaColorMap.has(tag)) schemaColorMap.set(tag, SCHEMA_PALETTE[schemaColorMap.size % SCHEMA_PALETTE.length])
  return schemaColorMap.get(tag) || '#5B8FF9'
}
const graphOptions: VisOptions = {
  autoResize: true,
  layout: { improvedLayout: true },
  physics: {
    stabilization: { iterations: 150, fit: true },
    forceAtlas2Based: {
      gravitationalConstant: -80,
      centralGravity: 0.02,
      springLength: 250,
      springConstant: 0.08,
      avoidOverlap: 1,
    },
  },
  interaction: { hover: true, tooltipDelay: 150, dragNodes: true, dragView: true, zoomView: true },
  nodes: { shape: 'box', font: { face: 'Microsoft YaHei' } },
}
/** 节点标签截断：默认只展示 7 个字，其余缩略；title 在 hover 时显示完整名称 */
function truncateLabel(name: string, max = 7): string {
  const t = String(name || '')
  return t.length > max ? t.slice(0, max) + '…' : t
}
function graphNode(name: string, nodeId?: string): VisNode {
  return {
    id: nodeId ?? name,
    label: truncateLabel(name),
    title: name,
    shape: 'box' as const,
    color: { background: schemaColorFor(name), border: '#fff', highlight: { background: '#f56c6c', border: '#f56c6c' } },
    font: { color: '#fff', size: 13, face: 'Microsoft YaHei' },
    widthConstraint: { maximum: 160 },
    margin: { top: 8, bottom: 8, left: 10, right: 10 },
  }
}
function graphEdge(from: string, to: string, label: string, idx: number): VisEdge {
  return {
    id: 'grel' + idx,
    from,
    to,
    label,
    arrows: { to: { enabled: true, scaleFactor: 0.8 } },
    color: { color: '#9ca6b5', highlight: '#f56c6c' },
    font: { color: '#606266', size: 12, face: 'Microsoft YaHei', strokeWidth: 0, background: '#ffffff' },
    smooth: { enabled: true, type: 'dynamic', roundness: 0.5 },
    selfReferenceSize: 32,
  }
}


const entityFilter = ref('')
const entities = ref<EntityItem[]>([])
const entityLoading = ref(false)
const activeEntityId = ref('')
const activeEntity = ref<EntityDetailResp | null>(null)
const entityRelCount = ref(0)
const resolving = ref(false)
const deletingEntity = ref(false)
/* ---------- 实体名称修改 ---------- */
const renameVisible = ref(false)
const renamingEntity = ref(false)
const renameForm = reactive<{ name: string }>({ name: '' })
/* ---------- 实体属性编辑 ---------- */
const attrEditing = ref(false)
const attrDraft = ref<{ name: string; value: string; type?: string | null }[]>([])
const attrPick = ref<string>('')
const savingAttrs = ref(false)
const schemaEntityTypes = ref<EntityTypeResp[]>([])
const typeAttributeDefs = computed<AttributeDef[]>(() => {
  const t = activeEntity.value?.tag || ''
  if (!t) return []
  const et = schemaEntityTypes.value.find((x) => x.type_name === t)
  return (et?.attributes || []) as AttributeDef[]
})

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
const isImported = computed(() => currentTask.value?.status === 'imported')

/** 将 Neo4j 实体详情（{name,type,attributes,relations,props}）适配为前端 EntityDetailResp 结构 */
function neo4jDetailToEntityDetail(d: any): EntityDetailResp {
  return {
    entity_id: (d.props && d.props.entity_id) || d.id || '',
    name: d.name || (d.props && d.props.name) || '',
    tag: d.type || (d.props && d.props.type) || '',
    synonyms: (d.props && d.props.synonyms) || [],
    attributes: d.attributes || [],
    relations: d.relations || [],
    conflict_status: 'none',
  }
}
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

function onDetailTabChange(name: string | number) {
  // tab 切换后容器才可见 → nextTick 后重绘并 fit（修复拓扑图聚集左上角）
  if (name === 'relations') {
    nextTick(() => {
      setTimeout(() => {
        allNetwork?.redraw()
        allNetwork?.fit()
      }, 50)
    })
  } else if (name === 'entities') {
    nextTick(() => {
      setTimeout(() => {
        entityNetwork?.redraw()
        entityNetwork?.fit()
      }, 50)
    })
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
  await Promise.all([loadEntities(), loadRelations(), loadConflicts(), loadSchemaTypes()])
}

async function loadEntities() {
  if (!docId.value) return
  entityLoading.value = true
  try {
    if (isImported.value) {
      // 已入库：数据源为 Neo4j（MySQL 已清空）
      const res = await getTaskEntities(docId.value, undefined, 1, 100)
      entities.value = (res.items || []).map((n) => ({
        entity_id: n.id,
        entity_name: n.name,
        tag: n.type || n.type || '',
        synonyms: [],
        disambiguation: null,
        conflict_status: 'none',
        conflict_with: null,
      }))
      stats.entities = res.total || entities.value.length
    } else {
      const res = await listEntities(docId.value, 1, 100)
      entities.value = res.items || []
      stats.entities = res.total || entities.value.length
    }
    if (entities.value.length) selectEntity(entities.value[0])
  } finally {
    entityLoading.value = false
  }
}

async function selectEntity(item: EntityItem) {
  activeEntityId.value = item.entity_id
  attrEditing.value = false
  attrDraft.value = []
  try {
    const detail = isImported.value
      ? neo4jDetailToEntityDetail(await getNeo4jEntityDetail(item.entity_id))
      : await getEntityDetail(docId.value, item.entity_id)
    // 不把 activeEntity 置空：避免 v-else 分支卸载重建容器 DOM（旧 Network 指向废弃 canvas 导致空白）
    // 切换实体时销毁旧 entityNetwork，下一次 renderEntityGraph 用新容器重建
    if (entityNetwork) { entityNetwork.destroy(); entityNetwork = null }
    activeEntity.value = detail
    await renderEntityGraph(detail)
  } catch { /* 已提示 */ }
}

/* ---------- 实体属性编辑函数 ---------- */
const schemaRelationTypes = ref<RelationTypeResp[]>([])

async function loadSchemaTypes() {
  if (schemaEntityTypes.value.length && schemaRelationTypes.value.length) return
  try {
    const res = await getSchema()
    schemaEntityTypes.value = (res as { entity_types?: EntityTypeResp[] }).entity_types || []
    schemaRelationTypes.value = (res as { relation_types?: RelationTypeResp[] }).relation_types || []
  } catch { /* 已提示 */ }
}

function startEditAttrs() {
  if (!activeEntity.value) return
  attrDraft.value = (activeEntity.value.attributes || []).map((a) => ({ name: a.name, value: a.value, type: a.type || null }))
  attrPick.value = ''
  attrEditing.value = true
  loadSchemaTypes()
}

function addAttrRow() {
  attrDraft.value.push({ name: '', value: '', type: null })
}

function onPickAttr(name: string) {
  if (!name) return
  if (attrDraft.value.some((r) => r.name === name)) {
    ElMessage.info(`已存在属性「${name}」`)
    attrPick.value = ''
    return
  }
  const def = typeAttributeDefs.value.find((d) => d.attribute_name === name)
  attrDraft.value.push({ name, value: '', type: def?.attribute_type || null })
  attrPick.value = ''
}

async function saveAttrs() {
  if (!docId.value || !activeEntity.value) return
  savingAttrs.value = true
  try {
    const payload = attrDraft.value
      .map((r) => ({ name: (r.name || '').trim(), value: (r.value || '').trim(), type: r.type || null }))
      .filter((r) => r.name)
    let detail
    if (isImported.value) {
      // 已入库：属性写入 Neo4j 节点 attributes（JSON 字符串）
      const attrsDict: Record<string, string> = {}
      payload.forEach((r) => { if (r.name) attrsDict[r.name] = r.value })
      await updateNeo4jEntity(activeEntity.value.entity_id, { props: { attributes: JSON.stringify(attrsDict) } })
      detail = neo4jDetailToEntityDetail(await getNeo4jEntityDetail(activeEntity.value.entity_id))
    } else {
      detail = await updateEntityAttributes(docId.value, activeEntity.value.entity_id, payload)
    }
    activeEntity.value = detail
    attrEditing.value = false
    ElMessage.success('属性已保存')
    await loadEntities()
  } catch { /* 已提示 */ } finally {
    savingAttrs.value = false
  }
}

async function renderEntityGraph(detail: EntityDetailResp) {
  entityRelCount.value = 0
  const rels = (detail.relations || []) as RelationItem[]
  if (!rels.length) {
    if (entityNetwork) { entityNetwork.destroy(); entityNetwork = null }
    return
  }
  entityRelCount.value = rels.length
  await nextTick()
  if (!entityGraphRef.value) return
  const nodes: VisNode[] = []
  const edges: VisEdge[] = []
  // 节点 id 统一用 entity_id（避免同名 name 重复 id 导致 vis-network 抛错：Cannot add item ... already exists）
  const nodeMap = new Map<string, true>()
  const addNode = (id: string, label: string) => {
    if (!id || nodeMap.has(id)) return
    nodeMap.set(id, true)
    nodes.push(graphNode(label, id))
  }
  const selfId = detail.entity_id || detail.name || ''
  addNode(selfId, detail.name || '实体')
  rels.forEach((r, i) => {
    const fromId = r.relation_from || r.relation_from_name || '未知'
    const toId = r.relation_to || r.relation_to_name || '未知'
    addNode(fromId, r.relation_from_name || r.relation_from || '未知')
    addNode(toId, r.relation_to_name || r.relation_to || '未知')
    edges.push(graphEdge(fromId, toId, r.relation_name || r.relation_type || '', i))
  })
  try {
    // 若旧 entityNetwork 的 canvas 已不在当前容器内（容器被重建）→ 销毁重建
    if (entityNetwork) {
      const c = entityGraphRef.value.querySelector('canvas')
      if (!c) { entityNetwork.destroy(); entityNetwork = null }
    }
    if (!entityNetwork) {
      entityNetwork = new Network(entityGraphRef.value, { nodes, edges }, graphOptions)
      entityNetwork.on('dragEnd', () => entityNetwork?.redraw())
      entityNetwork.on('stabilizationIterationsDone', () => {
        entityNetwork?.fit()
      })
    } else {
      entityNetwork.setData({ nodes, edges })
    }
    setTimeout(() => { entityNetwork?.redraw(); entityNetwork?.fit() }, 60)
  } catch (err) {
    console.error('[抽取审核] 实体关系图渲染失败:', err)
  }
}

async function loadRelations() {
  if (!docId.value) return
  relationLoading.value = true
  try {
    if (isImported.value) {
      // 已入库：关系数据源为 Neo4j（by-task 子图）
      const data = await getNeo4jGraphByTask(docId.value, 500)
      relations.value = (data.relations || []).map((r) => ({
        relation_id: r.id,
        relation_from: r.from,
        relation_from_name: nodeName(r.from),
        relation_to: r.to,
        relation_to_name: nodeName(r.to),
        relation_type: r.relation,
        relation_name: r.relation,
      }))
      stats.relations = relations.value.length
    } else {
      const res = await listRelations(docId.value, 1, 100)
      relations.value = res.items || []
      stats.relations = res.total || relations.value.length
    }
    await renderAllGraph()
  } finally {
    relationLoading.value = false
  }
}

/** 已入库模式下从 nodes 缓存取节点名（Neo4j 关系只有 id） */
function nodeName(id: string): string {
  const n = entities.value.find((e) => e.entity_id === id)
  return n?.entity_name || id
}

async function renderAllGraph() {
  if (!allGraphRef.value) return
  const nodes: VisNode[] = []
  const edges: VisEdge[] = []
  const nodeMap = new Map<string, boolean>()
  const addNode = (id: string, label: string) => {
    if (!id || nodeMap.has(id)) return
    nodeMap.set(id, true)
    nodes.push(graphNode(label, id))
  }
  relations.value.forEach((r, i) => {
    const fromId = r.relation_from || r.relation_from_name || '未知'
    const toId = r.relation_to || r.relation_to_name || '未知'
    addNode(fromId, r.relation_from_name || r.relation_from || '未知')
    addNode(toId, r.relation_to_name || r.relation_to || '未知')
    edges.push(graphEdge(fromId, toId, r.relation_name || r.relation_type || '', i))
  })
  await nextTick()
  try {
    if (!allNetwork) {
      allNetwork = new Network(allGraphRef.value, { nodes, edges }, graphOptions)
      allNetwork.on('dragEnd', () => allNetwork?.redraw())
      allNetwork.on('stabilizationIterationsDone', () => {
        allNetwork?.fit()
      })
    } else {
      allNetwork.setData({ nodes, edges })
    }
    // 仅当 relations tab 可见时才 fit（隐藏时容器 0 尺寸会聚集左上角）
    if (activeTab.value === 'relations') {
      setTimeout(() => { allNetwork?.redraw(); allNetwork?.fit() }, 60)
    }
  } catch (err) {
    console.error('[抽取审核] 全任务关系图渲染失败:', err)
  }
}

/* ---------- 关系编辑（源实体 → 关系 → 目标实体） ---------- */
const relEditVisible = ref(false)
const relEditSaving = ref(false)
const relEditForm = reactive<{ relation_id: string; from: string; relation: string; to: string }>({
  relation_id: '', from: '', relation: '', to: '',
})

/** 当前实体相关的关系（从全局 relations 过滤，与关系审核界面共享同一份数据 → 修改后自动同步） */
const activeEntityRelations = computed<RelationItem[]>(() => {
  const eid = activeEntity.value?.entity_id || activeEntityId.value
  if (!eid) return []
  return relations.value.filter((r) => (r.relation_from || '') === eid || (r.relation_to || '') === eid)
})

/** 源实体（by id）→ 该实体类型（tag）相关的 schema 关系 */
const relationOptionsForFrom = computed<RelationTypeResp[]>(() => {
  const ent = entities.value.find((e) => e.entity_id === relEditForm.from)
  const tag = (ent?.tag || '').trim()
  if (!tag) return schemaRelationTypes.value
  return schemaRelationTypes.value.filter((r) => {
    const ft = (r.from_type || '').trim()
    const tt = (r.to_type || '').trim()
    return ft === tag || tt === tag
  })
})

/** 可选目标实体：实体 tag 匹配当前选中关系的 to_type（或 from_type） */
const relationTargetOptions = computed<EntityItem[]>(() => {
  const rt = schemaRelationTypes.value.find((r) => r.relation_name === relEditForm.relation)
  const targetType = (rt?.to_type || '').trim()
  if (!targetType) return entities.value
  const matched = entities.value.filter((e) => (e.tag || '').trim() === targetType)
  return matched.length ? matched : entities.value
})

function openRelationEdit(row: RelationItem) {
  relEditForm.relation_id = row.relation_id
  relEditForm.from = row.relation_from || ''
  relEditForm.relation = row.relation_name || row.relation_type || ''
  relEditForm.to = row.relation_to || ''
  relEditVisible.value = true
  loadSchemaTypes()
}

function onRelEditFromChange() {
  // 源实体变更：关系选项也许失效
  const opt = relationOptionsForFrom.value
  if (!opt.some((r) => r.relation_name === relEditForm.relation)) {
    relEditForm.relation = ''
  }
}

function onRelEditRelationChange() {
  // 关系的 to_type 变化 → 目标实体过滤；不在选项里则清空
  const opts = relationTargetOptions.value
  if (relEditForm.to && !opts.some((e) => e.entity_id === relEditForm.to)) {
    relEditForm.to = ''
  }
}

async function submitRelationEdit() {
  if (!docId.value) return
  if (!relEditForm.from || !relEditForm.relation || !relEditForm.to) {
    ElMessage.warning('请选择源实体、关系、目标实体')
    return
  }
  relEditSaving.value = true
  try {
    if (isImported.value) {
      // 已入库：Neo4j 无关系更新接口 → 删除旧关系 + 添加新关系
      await deleteNeo4jRelation(relEditForm.relation_id)
      await addNeo4jRelation(relEditForm.from, relEditForm.relation, relEditForm.to)
    } else {
      await updateRelation(docId.value, relEditForm.relation_id, {
        from: relEditForm.from,
        relation: relEditForm.relation,
        to: relEditForm.to,
      })
    }
    ElMessage.success('关系已更新')
    relEditVisible.value = false
    await loadRelations()           // 重拉关系 → renderAllGraph（全任务图）+ activeEntityRelations
    // 重新拉当前实体详情（relations 已变）→ 重渲染实体拓扑图
    if (activeEntity.value) {
      const fresh = isImported.value
        ? neo4jDetailToEntityDetail(await getNeo4jEntityDetail(activeEntity.value.entity_id))
        : await getEntityDetail(docId.value, activeEntity.value.entity_id)
      if (entityNetwork) { entityNetwork.destroy(); entityNetwork = null }
      activeEntity.value = fresh
      await renderEntityGraph(fresh)
    }
    await loadEntities()
  } catch { /* 已提示 */ } finally {
    relEditSaving.value = false
  }
}

async function removeRelation(row: RelationItem) {
  try {
    await ElMessageBox.confirm('确认删除该关系吗？', '删除关系', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch { return }
  try {
    if (isImported.value) {
      await deleteNeo4jRelation(row.relation_id)
    } else {
      await deleteRelation(docId.value, row.relation_id)
    }
    ElMessage.success('关系已删除')
    await loadRelations()
    if (activeEntity.value) {
      const fresh = isImported.value
        ? neo4jDetailToEntityDetail(await getNeo4jEntityDetail(activeEntity.value.entity_id))
        : await getEntityDetail(docId.value, activeEntity.value.entity_id)
      if (entityNetwork) { entityNetwork.destroy(); entityNetwork = null }
      activeEntity.value = fresh
      await renderEntityGraph(fresh)
    }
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

function openEntityRename() {
  if (!activeEntity.value) return
  renameForm.name = activeEntity.value.name || ''
  renameVisible.value = true
}

async function submitRename() {
  if (!docId.value || !activeEntity.value) return
  const newName = (renameForm.name || '').trim()
  if (!newName) {
    ElMessage.warning('请输入实体名称')
    return
  }
  renamingEntity.value = true
  try {
    let detail
    if (isImported.value) {
      // 已入库：直接改 Neo4j 节点 name
      await updateNeo4jEntity(activeEntity.value.entity_id, { name: newName })
      detail = neo4jDetailToEntityDetail(await getNeo4jEntityDetail(activeEntity.value.entity_id))
    } else {
      detail = await updateEntity(docId.value, activeEntity.value.entity_id, { entity_name: newName })
      // 后端已同步关系表的 relation_from_name / relation_to_name
    }
    activeEntity.value = detail
    renameVisible.value = false
    // 刷新实体列表 + 关系列表（关系 *_name 已更新）→ 拓扑图同步
    await loadEntities()
    await loadRelations()
    if (activeEntity.value) {
      const fresh = isImported.value
        ? neo4jDetailToEntityDetail(await getNeo4jEntityDetail(activeEntity.value.entity_id))
        : await getEntityDetail(docId.value, activeEntity.value.entity_id)
      if (entityNetwork) { entityNetwork.destroy(); entityNetwork = null }
      activeEntity.value = fresh
      await renderEntityGraph(fresh)
    }
    ElMessage.success('实体名称已更新，关系已同步')
  } catch { /* 已提示 */ } finally {
    renamingEntity.value = false
  }
}

async function removeEntity() {
  if (!docId.value || !activeEntity.value) return
  try {
    await ElMessageBox.confirm(`确认删除实体「${activeEntity.value.name}」吗？其属性与关联关系也会一并删除。`, '删除实体', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
  } catch { return }
  deletingEntity.value = true
  try {
    if (isImported.value) {
      await deleteNeo4jEntity(activeEntity.value.entity_id)
    } else {
      await deleteEntity(docId.value, activeEntity.value.entity_id)
    }
    ElMessage.success('实体已删除')
    activeEntity.value = null
    activeEntityId.value = ''
    await Promise.all([loadEntities(), loadRelations(), loadConflicts()])
  } catch { /* 已提示 */ } finally {
    deletingEntity.value = false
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
    // 审核完成后自动关闭详情弹窗
    detailVisible.value = false
    await loadTasks()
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
.attr-edit-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.attr-edit-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
}
</style>
