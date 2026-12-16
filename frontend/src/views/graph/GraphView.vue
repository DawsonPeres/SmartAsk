<template>
  <div class="page-container">
    <PageHeader title="知识图谱" />

    <div class="kg-layout">
      <!-- 左侧：双维度折叠面板 -->
      <div class="kg-sidebar">
        <el-collapse v-model="activePanels" accordion>
          <!-- 概念维度 -->
          <el-collapse-item name="concept" title="概念实体">
            <div class="dim-toolbar">
              <el-input v-model="conceptKeyword" placeholder="搜索概念" clearable size="small" @input="filterConcepts" />
            </div>
            <div class="dim-list">
              <div v-for="c in filteredConcepts" :key="c.type_code || c.type_name" class="concept-item">
                <div class="concept-head" @click="toggleConcept(c)">
                  <span class="concept-name">{{ c.type_name }}</span>
                  <span class="concept-code">{{ c.type_code }}</span>
                  <el-icon class="concept-arrow"><ArrowRight v-if="activeConcept !== (c.type_name || c.type_code)" /><ArrowDown v-else /></el-icon>
                </div>
                <!-- 概念下实体列表 -->
                <div v-if="activeConcept === (c.type_name || c.type_code)" class="entity-sub-list">
                  <div class="sub-toolbar">
                    <el-input v-model="conceptEntityKeyword" placeholder="搜索实体" clearable size="small" @input="loadConceptEntities(1)" />
                  </div>
                  <div v-loading="conceptEntitiesLoading" class="sub-items">
                    <div v-for="e in conceptEntities" :key="e.id" class="entity-item" @click="openEntityGraph(e)">
                      <span class="entity-name">{{ e.name }}</span>
                      <span class="entity-type">{{ e.type || '未知' }}</span>
                    </div>
                    <EmptyState v-if="!conceptEntitiesLoading && !conceptEntities.length" description="该概念暂无实体" :image-size="50" />
                  </div>
                  <div v-if="conceptTotal > conceptPageSize" class="sub-pager">
                    <el-button link size="small" :disabled="conceptPage <= 1" @click="conceptPage--; loadConceptEntities()">上一页</el-button>
                    <span class="pager-info">{{ conceptPage }} / {{ Math.ceil(conceptTotal / conceptPageSize) }}</span>
                    <el-button link size="small" :disabled="conceptPage * conceptPageSize >= conceptTotal" @click="conceptPage++; loadConceptEntities()">下一页</el-button>
                  </div>
                </div>
              </div>
              <EmptyState v-if="!filteredConcepts.length" description="暂无概念" :image-size="50" />
            </div>
          </el-collapse-item>

          <!-- 抽取任务维度 -->
          <el-collapse-item name="task" title="抽取任务">
            <div class="dim-toolbar">
              <el-input v-model="taskKeyword" placeholder="搜索文件名" clearable size="small" @input="filterTasks" />
            </div>
            <div class="dim-list">
              <div v-for="f in filteredTasks" :key="f.file_id" class="concept-item">
                <div class="concept-head" @click="toggleTask(f)">
                  <span class="concept-name">{{ f.file_name }}</span>
                  <el-icon class="concept-arrow"><ArrowRight v-if="activeTask !== f.file_id" /><ArrowDown v-else /></el-icon>
                </div>
                <!-- 任务下实体列表 -->
                <div v-if="activeTask === f.file_id" class="entity-sub-list">
                  <div class="sub-toolbar">
                    <el-input v-model="taskEntityKeyword" placeholder="搜索实体" clearable size="small" @input="loadTaskEntities(1)" />
                  </div>
                  <div v-loading="taskEntitiesLoading" class="sub-items">
                    <div v-for="e in taskEntities" :key="e.id" class="entity-item" @click="openEntityGraph(e)">
                      <span class="entity-name">{{ e.name }}</span>
                      <span class="entity-type">{{ e.type || '未知' }}</span>
                    </div>
                    <EmptyState v-if="!taskEntitiesLoading && !taskEntities.length" description="该任务暂无实体" :image-size="50" />
                  </div>
                  <div v-if="taskTotal > taskPageSize" class="sub-pager">
                    <el-button link size="small" :disabled="taskPage <= 1" @click="taskPage--; loadTaskEntities()">上一页</el-button>
                    <span class="pager-info">{{ taskPage }} / {{ Math.ceil(taskTotal / taskPageSize) }}</span>
                    <el-button link size="small" :disabled="taskPage * taskPageSize >= taskTotal" @click="taskPage++; loadTaskEntities()">下一页</el-button>
                  </div>
                </div>
              </div>
              <EmptyState v-if="!filteredTasks.length" description="暂无文件" :image-size="50" />
            </div>
          </el-collapse-item>
        </el-collapse>
      </div>

      <!-- 右侧：提示/空态 -->
      <div class="kg-main">
        <EmptyState description="从左侧选择概念或抽取任务，点击实体查看拓扑图" />
      </div>
    </div>

    <!-- 实体拓扑弹窗 -->
    <el-dialog
      v-model="graphDialog.visible"
      :title="graphDialog.title"
      width="80%"
      top="5vh"
      class="graph-dialog"
      destroy-on-close
      @closed="destroyDialogGraph"
    >
      <div class="dialog-toolbar">
        <span class="text-secondary">默认展示两层，点击节点可继续探索</span>
        <el-button size="small" :icon="Refresh" @click="resetDialogGraph">重置</el-button>
      </div>
      <div class="dialog-legend">
        <div v-for="item in dialogLegendItems" :key="item.tag" class="legend-item">
          <span class="legend-dot" :style="{ background: item.color }"></span>
          <span>{{ item.tag }}</span>
        </div>
        <div v-if="!dialogLegendItems.length" class="legend-item">
          <span class="legend-dot" style="background: #409eff"></span>
          <span>未知类型</span>
        </div>
      </div>
      <div class="dialog-body">
        <div ref="dialogGraphRef" class="dialog-graph" v-loading="dialogLoading"></div>

        <!-- 右侧编辑面板 -->
        <div class="dialog-editor">
          <div v-if="!selectedNodeId && !selectedRelId" class="editor-hint">
            <EmptyState description="点击节点或连线进行编辑" :image-size="50" />
          </div>

          <!-- 实体编辑 -->
          <template v-else-if="selectedNodeId">
            <div class="editor-title">
              实体编辑
              <el-button size="small" type="primary" plain @click="clearSelection">取消选择</el-button>
            </div>
            <div v-if="selectedEntity" class="editor-block">
              <div class="editor-label">名称</div>
              <el-input v-model="entityEdit.name" size="small" placeholder="实体名称" />
              <div class="editor-label">类型</div>
              <el-tag size="small" type="info">{{ selectedEntity.type || '未知' }}</el-tag>
              <div class="editor-label">属性</div>
              <div v-for="(row, idx) in entityEdit.props" :key="idx" class="prop-row">
                <el-input v-model="row.key" size="small" placeholder="属性名" style="width: 40%" />
                <el-input v-model="row.value" size="small" placeholder="属性值" style="width: 46%" />
                <el-button link type="danger" size="small" @click="entityEdit.props.splice(idx, 1)">删</el-button>
              </div>
              <el-button size="small" @click="entityEdit.props.push({ key: '', value: '' })">添加属性</el-button>
              <div class="editor-actions">
                <el-button type="primary" size="small" :loading="savingEntity" @click="saveEntityEdit">保存修改</el-button>
                <el-button type="danger" size="small" :loading="deletingEntity" @click="deleteSelectedEntity">删除实体</el-button>
              </div>

              <!-- 该实体关系列表 -->
              <div class="editor-label">关系（{{ entityRels.length }}）</div>
              <div v-for="r in entityRels" :key="r.id" class="rel-row">
                <span class="rel-text">{{ r.from === selectedNodeId ? r.relation + ' → ' + relTargetName(r) : relSourceName(r) + ' → ' + r.relation }}</span>
                <el-button link type="danger" size="small" @click="deleteRelationById(r.id)">删</el-button>
              </div>
              <EmptyState v-if="!entityRels.length" description="暂无关系" :image-size="30" />

              <!-- 添加关系 -->
              <div class="editor-label">添加关系</div>
              <el-select v-model="newRel.to" filterable size="small" placeholder="目标实体" style="width: 100%">
                <el-option v-for="n in dialogNodesCache.filter(x => x.id !== selectedNodeId)" :key="n.id" :value="n.id" :label="n.name" />
              </el-select>
              <el-select v-model="newRel.relation" filterable size="small" placeholder="关系类型" style="width: 100%; margin-top: 6px">
                <el-option v-for="rt in schemaRelationTypes" :key="rt.relation_name" :value="rt.relation_name" :label="rt.relation_name" />
              </el-select>
              <el-button type="primary" size="small" style="margin-top: 6px" :loading="addingRel" @click="addNewRelation">添加关系</el-button>
            </div>
          </template>

          <!-- 关系编辑 -->
          <template v-else>
            <div class="editor-title">
              关系编辑
              <el-button size="small" type="primary" plain @click="clearSelection">取消选择</el-button>
            </div>
            <div v-if="selectedRel" class="editor-block">
              <div class="editor-label">关系</div>
              <div class="rel-detail">{{ relSourceName(selectedRel) }} → {{ selectedRel.relation }} → {{ relTargetName(selectedRel) }}</div>
              <el-button type="danger" size="small" :loading="deletingRel" @click="deleteSelectedRelation">删除关系</el-button>
            </div>
          </template>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, nextTick, onMounted, onUnmounted } from 'vue'
import { Network, type Edge as VisEdge, type Node as VisNode, type Options as VisOptions } from 'vis-network/standalone'
import { ArrowRight, ArrowDown, Refresh } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { getSchema } from '@/api/schema'
import { listFiles } from '@/api/file'
import { getConceptEntities, getTaskEntities, getNeo4jGraphByEntity, expandNeo4jEntity,
  getNeo4jEntityDetail, updateNeo4jEntity, deleteNeo4jEntity, addNeo4jRelation, deleteNeo4jRelation } from '@/api/graph'
import type { EntityTypeResp } from '@/types/schema'
import type { FileListResp } from '@/types/file'
import type { Neo4jNode, Neo4jRel, Neo4jGraphData } from '@/types/graph'
import type { RelationTypeResp } from '@/types/schema'

/* ---------- 概念维度 ---------- */
const activePanels = ref<string[]>(['concept'])
const concepts = ref<EntityTypeResp[]>([])
const filteredConcepts = ref<EntityTypeResp[]>([])
const conceptKeyword = ref('')
const activeConcept = ref('')
const conceptEntities = ref<Neo4jNode[]>([])
const conceptEntitiesLoading = ref(false)
const conceptEntityKeyword = ref('')
const conceptPage = ref(1)
const conceptPageSize = 50
const conceptTotal = ref(0)

async function loadConcepts() {
  try {
    const res = await getSchema()
    concepts.value = (res.entity_types || []).filter((e) => e.type_code)
    filteredConcepts.value = concepts.value
  } catch { /* 已提示 */ }
}

function filterConcepts() {
  const kw = conceptKeyword.value.trim()
  filteredConcepts.value = kw
    ? concepts.value.filter((c) => c.type_name.includes(kw) || (c.type_code || '').includes(kw))
    : concepts.value
}

function toggleConcept(c: EntityTypeResp) {
  // 后端按 type_name（中文标签）查询 Neo4j 节点
  const key = c.type_name || c.type_code || ''
  if (activeConcept.value === key) {
    activeConcept.value = ''
    conceptEntities.value = []
  } else {
    activeConcept.value = key
    conceptEntityKeyword.value = ''
    conceptPage.value = 1
    loadConceptEntities(1)
  }
}

async function loadConceptEntities(page = conceptPage.value) {
  if (!activeConcept.value) return
  conceptEntitiesLoading.value = true
  try {
    const res = await getConceptEntities(activeConcept.value, conceptEntityKeyword.value.trim() || undefined, page, conceptPageSize)
    conceptEntities.value = res.items || []
    conceptTotal.value = res.total || 0
    conceptPage.value = page
  } catch { /* 已提示 */ } finally {
    conceptEntitiesLoading.value = false
  }
}

/* ---------- 抽取任务维度 ---------- */
const tasks = ref<FileListResp[]>([])
const filteredTasks = ref<FileListResp[]>([])
const taskKeyword = ref('')
const activeTask = ref('')
const taskEntities = ref<Neo4jNode[]>([])
const taskEntitiesLoading = ref(false)
const taskEntityKeyword = ref('')
const taskPage = ref(1)
const taskPageSize = 50
const taskTotal = ref(0)

async function loadTasks() {
  try {
    const res = await listFiles({ page: 1, page_size: 100 })
    tasks.value = res.items || []
    filteredTasks.value = tasks.value
  } catch { /* 已提示 */ }
}

function filterTasks() {
  const kw = taskKeyword.value.trim()
  filteredTasks.value = kw ? tasks.value.filter((f) => f.file_name.includes(kw)) : tasks.value
}

function toggleTask(f: FileListResp) {
  if (activeTask.value === f.file_id) {
    activeTask.value = ''
    taskEntities.value = []
  } else {
    activeTask.value = f.file_id
    taskEntityKeyword.value = ''
    taskPage.value = 1
    loadTaskEntities(1)
  }
}

async function loadTaskEntities(page = taskPage.value) {
  if (!activeTask.value) return
  taskEntitiesLoading.value = true
  try {
    const res = await getTaskEntities(activeTask.value, taskEntityKeyword.value.trim() || undefined, page, taskPageSize)
    taskEntities.value = res.items || []
    taskTotal.value = res.total || 0
    taskPage.value = page
  } catch { /* 已提示 */ } finally {
    taskEntitiesLoading.value = false
  }
}

/* ---------- 实体拓扑弹窗 ---------- */
const graphDialog = reactive({ visible: false, title: '', loading: false })
const dialogGraphRef = ref<HTMLDivElement | null>(null)
const dialogLegendItems = ref<{ tag: string; color: string }[]>([])
const dialogLoading = ref(false)
let dialogNetwork: Network | null = null
const dialogNodesCache = ref<Neo4jNode[]>([])
const dialogRelsCache = ref<Neo4jRel[]>([])

/* ---------- 实体/关系编辑 ---------- */
const selectedNodeId = ref('')
const selectedRelId = ref('')
const entityEdit = reactive<{ name: string; props: { key: string; value: string }[] }>({ name: '', props: [] })
const newRel = reactive<{ to: string; relation: string }>({ to: '', relation: '' })
const savingEntity = ref(false)
const deletingEntity = ref(false)
const deletingRel = ref(false)
const addingRel = ref(false)
const schemaRelationTypes = ref<RelationTypeResp[]>([])

const selectedEntity = computed<Neo4jNode | null>(() =>
  dialogNodesCache.value.find((n) => n.id === selectedNodeId.value) || null
)
const selectedRel = computed<Neo4jRel | null>(() =>
  dialogRelsCache.value.find((r) => r.id === selectedRelId.value) || null
)
const entityRels = computed<Neo4jRel[]>(() =>
  dialogRelsCache.value.filter((r) => r.from === selectedNodeId.value || r.to === selectedNodeId.value)
)

function relSourceName(r: Neo4jRel): string {
  const n = dialogNodesCache.value.find((x) => x.id === r.from)
  return n?.name || r.from
}
function relTargetName(r: Neo4jRel): string {
  const n = dialogNodesCache.value.find((x) => x.id === r.to)
  return n?.name || r.to
}
function clearSelection() {
  selectedNodeId.value = ''
  selectedRelId.value = ''
}
function selectNode(nodeId: string) {
  clearSelection()
  selectedNodeId.value = nodeId
  const n = dialogNodesCache.value.find((x) => x.id === nodeId)
  entityEdit.name = n?.name || ''
  entityEdit.props = Object.entries(n?.props || {})
    .filter(([k]) => !['entity_id', 'element_id'].includes(k))
    .map(([key, value]) => ({ key, value: String(value ?? '') }))
  newRel.to = ''
  newRel.relation = ''
  loadSchemaRelationTypes()
}
async function loadSchemaRelationTypes() {
  if (schemaRelationTypes.value.length) return
  try {
    const res = await getSchema()
    schemaRelationTypes.value = (res.relation_types || []) as RelationTypeResp[]
  } catch { /* 已提示 */ }
}
async function saveEntityEdit() {
  if (!selectedNodeId.value) return
  const name = (entityEdit.name || '').trim()
  if (!name) { ElMessage.warning('请输入实体名称'); return }
  savingEntity.value = true
  try {
    const props: Record<string, unknown> = {}
    entityEdit.props.forEach((r) => {
      const k = (r.key || '').trim()
      if (k) props[k] = r.value
    })
    await updateNeo4jEntity(selectedNodeId.value, { name, props })
    ElMessage.success('实体已更新')
    await refreshDialogGraph()
  } catch { /* 已提示 */ } finally { savingEntity.value = false }
}
async function deleteSelectedEntity() {
  if (!selectedNodeId.value) return
  try {
    await ElMessageBox.confirm('确认删除该实体及其所有关系吗？', '删除实体', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch { return }
  deletingEntity.value = true
  try {
    await deleteNeo4jEntity(selectedNodeId.value)
    ElMessage.success('实体已删除')
    clearSelection()
    await refreshDialogGraph()
  } catch { /* 已提示 */ } finally { deletingEntity.value = false }
}
async function deleteRelationById(relId: string) {
  try {
    await ElMessageBox.confirm('确认删除该关系吗？', '删除关系', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch { return }
  deletingRel.value = true
  try {
    await deleteNeo4jRelation(relId)
    ElMessage.success('关系已删除')
    selectedRelId.value = ''
    await refreshDialogGraph()
  } catch { /* 已提示 */ } finally { deletingRel.value = false }
}
async function deleteSelectedRelation() {
  if (!selectedRelId.value) return
  await deleteRelationById(selectedRelId.value)
}
async function addNewRelation() {
  if (!selectedNodeId.value) return
  if (!newRel.to || !newRel.relation) { ElMessage.warning('请选择目标实体和关系类型'); return }
  addingRel.value = true
  try {
    await addNeo4jRelation(selectedNodeId.value, newRel.relation, newRel.to)
    ElMessage.success('关系已添加')
    newRel.to = ''
    newRel.relation = ''
    await refreshDialogGraph()
  } catch { /* 已提示 */ } finally { addingRel.value = false }
}
/** 刷新当前中心实体两层拓扑 */
async function refreshDialogGraph() {
  const center = dialogNodesCache.value[0]
  if (!center) return
  dialogLoading.value = true
  try {
    dialogNodesCache.value = []
    dialogRelsCache.value = []
    const data = await getNeo4jGraphByEntity(center.id, 2)
    applyDialogData(data, false)
  } catch { /* 已提示 */ } finally { dialogLoading.value = false }
}

const PALETTE = ['#5B8FF9', '#61DDAA', '#65789B', '#F6BD16', '#7262FD', '#78D3F8', '#9661BC', '#F6903D', '#008685', '#F08BB4']
const tagColorMap = new Map<string, string>()
function colorForTag(tag: string | null | undefined): string {
  const t = (tag || '').trim() || '未知'
  if (!tagColorMap.has(t)) tagColorMap.set(t, PALETTE[tagColorMap.size % PALETTE.length])
  return tagColorMap.get(t) || '#5B8FF9'
}

async function openEntityGraph(node: Neo4jNode) {
  graphDialog.title = `实体拓扑：${node.name}`
  graphDialog.visible = true
  dialogLoading.value = true
  dialogNodesCache.value = []
  dialogRelsCache.value = []
  dialogLegendItems.value = []
  try {
    const data = await getNeo4jGraphByEntity(node.id, 2) // 默认两层
    applyDialogData(data, false)
  } catch { /* 已提示 */ } finally {
    dialogLoading.value = false
  }
}

async function resetDialogGraph() {
  if (!graphDialog.visible) return
  dialogLoading.value = true
  try {
    // 重置为当前中心实体两层（用缓存中第一个节点作为中心）
    const center = dialogNodesCache.value[0]
    if (center) {
      dialogNodesCache.value = []
      dialogRelsCache.value = []
      const data = await getNeo4jGraphByEntity(center.id, 2)
      applyDialogData(data, false)
    }
  } catch { /* 已提示 */ } finally {
    dialogLoading.value = false
  }
}

/** 点击节点下钻（1 跳增量） */
async function expandDialogEntity(entityId: string) {
  dialogLoading.value = true
  try {
    const data = await expandNeo4jEntity(entityId)
    applyDialogData(data, true)
  } catch { /* 已提示 */ } finally {
    dialogLoading.value = false
  }
}

function applyDialogData(data: Neo4jGraphData, incremental: boolean) {
  const nodes = data.entities || []
  const rels = data.relations || []
  if (!incremental) {
    dialogNodesCache.value = nodes
    dialogRelsCache.value = rels
  } else {
    const nodeMap = new Map(dialogNodesCache.value.map((n) => [n.id, n]))
    nodes.forEach((n) => nodeMap.set(n.id, n))
    dialogNodesCache.value = [...nodeMap.values()]
    const relKey = (r: Neo4jRel) => `${r.from}->${r.relation}->${r.to}`
    const relMap = new Map(dialogRelsCache.value.map((r) => [relKey(r), r]))
    rels.forEach((r) => relMap.set(relKey(r), r))
    dialogRelsCache.value = [...relMap.values()]
  }
  if (!dialogNodesCache.value.length && !dialogRelsCache.value.length) {
    ElMessage.info('该实体暂无关联')
    return
  }
  renderDialogGraph(dialogNodesCache.value, dialogRelsCache.value)
  if (incremental) dialogNetwork?.fit()
}

async function renderDialogGraph(nodes: Neo4jNode[], rels: Neo4jRel[]) {
  await nextTick()
  const container = dialogGraphRef.value
  if (!container) return
  if (!container.clientWidth || !container.clientHeight) {
    await new Promise((r) => setTimeout(r, 100))
  }
  const visNodes: VisNode[] = nodes.map((n) => ({
    id: n.id,
    label: n.name,
    shape: 'box' as const,
    color: { background: colorForTag(n.type), border: '#fff', highlight: { background: '#f56c6c', border: '#f56c6c' } },
    font: { color: '#fff', size: 13, face: 'Microsoft YaHei' },
    widthConstraint: { maximum: 160 },
    margin: { top: 8, bottom: 8, left: 10, right: 10 },
    title: `${n.name}（${n.type || '未知'}）`,
  }))
  const visEdges: VisEdge[] = rels.map((r, i) => ({
    id: 'ex' + i + '-' + r.id,
    from: r.from,
    to: r.to,
    label: r.relation,
    arrows: { to: { enabled: true, scaleFactor: 0.8 } },
    color: { color: '#9ca6b5', highlight: '#f56c6c' },
    font: { color: '#606266', size: 12, face: 'Microsoft YaHei', strokeWidth: 0, background: '#ffffff' },
    smooth: { enabled: true, type: 'dynamic', roundness: 0.5 },
    selfReferenceSize: 32,
  }))
  const tags = [...new Set(nodes.map((n) => n.type || '未知').filter(Boolean))]
  dialogLegendItems.value = tags.map((t) => ({ tag: t, color: colorForTag(t) }))
  try {
    if (!dialogNetwork) {
      const options: VisOptions = {
        autoResize: true,
        layout: { improvedLayout: true },
        physics: {
          stabilization: { iterations: 150 },
          forceAtlas2Based: { gravitationalConstant: -80, centralGravity: 0.02, springLength: 180, springConstant: 0.08, avoidOverlap: 1 },
        },
        interaction: { hover: true, tooltipDelay: 150, dragNodes: true, dragView: true, zoomView: true },
        nodes: { shape: 'box', font: { face: 'Microsoft YaHei' } },
      }
      dialogNetwork = new Network(container, { nodes: visNodes, edges: visEdges }, options)
      dialogNetwork.on('doubleClick', (params) => {
        if (params.nodes && params.nodes.length) {
          expandDialogEntity(String(params.nodes[0]))
        }
      })
      dialogNetwork.on('click', (params) => {
        if (params.nodes && params.nodes.length) {
          selectNode(String(params.nodes[0]))
        } else if (params.edges && params.edges.length) {
          // 边 id 形如 ex{i}-{relId}，取最后一个 '-' 后段作为 relId
          const edgeId = String(params.edges[0])
          const idx = edgeId.lastIndexOf('-')
          const relId = idx >= 0 ? edgeId.slice(idx + 1) : edgeId
          const rel = dialogRelsCache.value.find((r) => r.id === relId)
          if (rel) {
            clearSelection()
            selectedRelId.value = rel.id
          }
        }
      })
      dialogNetwork.on('dragEnd', () => dialogNetwork?.redraw())
    } else {
      dialogNetwork.setData({ nodes: visNodes, edges: visEdges })
    }
    dialogNetwork.fit()
  } catch (err) {
    console.error('[GraphView] 弹窗渲染失败:', err)
    ElMessage.error('图谱渲染失败')
  }
}

function destroyDialogGraph() {
  if (dialogNetwork) {
    try { dialogNetwork.destroy() } catch (e) { /* 忽略 */ }
    dialogNetwork = null
  }
  dialogNodesCache.value = []
  dialogRelsCache.value = []
  dialogLegendItems.value = []
}

onMounted(() => {
  loadConcepts()
  loadTasks()
})

onUnmounted(() => {
  destroyDialogGraph()
})
</script>

<style scoped>
.kg-layout {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}
.kg-sidebar {
  width: 380px;
  flex-shrink: 0;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
  padding: 12px;
  max-height: calc(100vh - 140px);
  overflow-y: auto;
  display: flex;
  flex-direction: column;
}
.dim-toolbar {
  margin-bottom: 8px;
}
.dim-list {
  min-height: 0;
}
.concept-item {
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  margin-bottom: 6px;
  overflow: hidden;
}
.concept-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  cursor: pointer;
  background: #f8f9fb;
}
.concept-head:hover {
  background: #eef2ff;
}
.concept-name {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}
.concept-code {
  font-size: 12px;
  color: #909399;
}
.concept-arrow {
  margin-left: auto;
  color: #909399;
}
.entity-sub-list {
  border-top: 1px solid #e4e7ed;
  padding: 6px 8px;
  background: #fff;
}
.sub-toolbar {
  margin-bottom: 6px;
}
.sub-items {
  max-height: 220px;
  overflow-y: auto;
}
.entity-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 4px;
  cursor: pointer;
}
.entity-item:hover {
  background: #ecf5ff;
}
.entity-name {
  font-size: 13px;
  color: #303133;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.entity-type {
  font-size: 12px;
  color: #909399;
  flex-shrink: 0;
}
.sub-pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 6px 0;
}
.pager-info {
  font-size: 12px;
  color: #909399;
}
.kg-main {
  flex: 1;
  min-width: 0;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
  min-height: 500px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.dialog-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.dialog-legend {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.legend-item {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: #606266;
}
.legend-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}
.dialog-body {
  display: flex;
  gap: 12px;
}
.dialog-graph {
  flex: 1;
  height: 65vh;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  background: #fafbfc;
}
.dialog-editor {
  width: 340px;
  flex-shrink: 0;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 12px;
  max-height: 65vh;
  overflow-y: auto;
}
.editor-hint {
  padding: 40px 0;
  text-align: center;
  color: #909399;
  font-size: 13px;
}
.editor-title {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.editor-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.editor-label {
  font-size: 12px;
  font-weight: 600;
  color: #606266;
  margin-top: 8px;
}
.prop-row {
  display: flex;
  align-items: center;
  gap: 4px;
}
.editor-actions {
  display: flex;
  gap: 6px;
  margin-top: 8px;
}
.rel-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  padding: 3px 0;
  border-bottom: 1px dashed #f0f0f0;
}
.rel-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #303133;
}
.rel-detail {
  font-size: 13px;
  color: #303133;
  padding: 6px 0;
}
</style>
