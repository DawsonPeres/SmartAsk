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
                  <el-icon class="concept-arrow"><ArrowRight v-if="activeConcept !== c.type_code" /><ArrowDown v-else /></el-icon>
                </div>
                <!-- 概念下实体列表 -->
                <div v-if="activeConcept === c.type_code" class="entity-sub-list">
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
      <div ref="dialogGraphRef" class="dialog-graph" v-loading="dialogLoading"></div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, nextTick, onMounted, onUnmounted } from 'vue'
import { Network, type Edge as VisEdge, type Node as VisNode, type Options as VisOptions } from 'vis-network/standalone'
import { ArrowRight, ArrowDown, Refresh } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { getSchema } from '@/api/schema'
import { listFiles } from '@/api/file'
import { getConceptEntities, getTaskEntities, getNeo4jGraphByEntity, expandNeo4jEntity } from '@/api/graph'
import type { EntityTypeResp } from '@/types/schema'
import type { FileListResp } from '@/types/file'
import type { Neo4jNode, Neo4jRel, Neo4jGraphData } from '@/types/graph'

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
  if (activeConcept.value === c.type_code) {
    activeConcept.value = ''
    conceptEntities.value = []
  } else {
    activeConcept.value = c.type_code || ''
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
.dialog-graph {
  height: 65vh;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  background: #fafbfc;
}
</style>
