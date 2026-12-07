<template>
  <div class="page-container">
    <PageHeader title="知识图谱">
      <el-button :icon="Refresh" @click="refreshKnowledge">刷新知识库</el-button>
    </PageHeader>

    <div class="page-card">
      <!-- 顶部工具条 -->
      <div class="toolbar">
        <el-select
          v-model="knowledgeId"
          placeholder="选择知识库"
          filterable
          style="width: 200px"
          @change="onKnowledgeChange"
        >
          <el-option v-for="kb in knowledgeBases" :key="kb.id" :value="String(kb.id)" :label="kb.name" />
        </el-select>
        <el-input
          v-model="keyword"
          placeholder="输入实体关键词"
          clearable
          style="width: 200px"
          @keyup.enter="doSearch"
          @clear="doSearch"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <div class="depth-wrap">
          <span class="label">深度</span>
          <el-input-number v-model="depth" :min="1" :max="3" size="small" style="width: 90px" />
        </div>
        <el-button type="primary" :icon="Search" :loading="searching" @click="doSearch">搜索</el-button>
        <el-radio-group v-model="mode" size="small">
          <el-radio-button value="search">搜索模式</el-radio-button>
          <el-radio-button value="browse">知识库模式</el-radio-button>
        </el-radio-group>
      </div>

      <!-- 知识库模式：实体列表 -->
      <div v-if="mode === 'browse'" class="entity-panel" v-loading="entitiesLoading">
        <div class="panel-title">实体列表（{{ totalEntities }}）</div>
        <el-scrollbar class="entity-scroll">
          <div
            v-for="item in entities"
            :key="item.entity_id"
            class="entity-item"
            :class="{ active: centerEntityId === item.entity_id }"
            @click="expandFromEntity(item.entity_id)"
          >
            <span class="entity-name">{{ item.entity_name }}</span>
            <el-tag v-if="item.tag" size="small" :style="tagStyle(item.tag)">{{ item.tag }}</el-tag>
          </div>
          <div v-if="!entities.length && !entitiesLoading" class="entity-empty">暂无实体，请先导入或抽取</div>
        </el-scrollbar>
      </div>

      <!-- 图例 + 图容器 -->
      <div v-if="hasGraph" class="graph-area">
        <div class="legend">
          <div class="legend-title">图例</div>
          <div v-for="item in legendItems" :key="item.tag" class="legend-item">
            <span class="legend-dot" :style="{ background: item.color }"></span>
            <span>{{ item.tag }}</span>
          </div>
          <div v-if="!legendItems.length" class="legend-item">
            <span class="legend-dot" style="background: #409eff"></span>
            <span>未知类型</span>
          </div>
        </div>
        <div ref="graphContainerRef" class="graph-container" v-loading="graphLoading"></div>
      </div>
      <EmptyState v-else-if="!loading" description="暂无图谱数据，请先选择知识库并搜索或浏览实体" />
    </div>

    <!-- 实体详情抽屉 -->
    <el-drawer v-model="detailDrawer.visible" :title="detailDrawer.title" size="420px" @closed="onDrawerClosed">
      <div v-if="detail" class="detail-body">
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="名称">{{ detail.entity_name }}</el-descriptions-item>
          <el-descriptions-item label="类型">{{ detail.tag || '-' }}</el-descriptions-item>
          <el-descriptions-item label="描述">{{ detail.desc || '-' }}</el-descriptions-item>
          <el-descriptions-item label="原文片段">
            <div class="fragment">{{ detail.fragment || '-' }}</div>
          </el-descriptions-item>
          <el-descriptions-item label="同义词">
            <div v-if="detail.synonyms && detail.synonyms.length" class="synonyms">
              <el-tag v-for="s in detail.synonyms" :key="s" size="small" class="syn-tag">{{ s }}</el-tag>
            </div>
            <span v-else>-</span>
          </el-descriptions-item>
        </el-descriptions>

        <div v-if="detail.attributes && detail.attributes.length" class="attr-section">
          <h4 class="section-title">属性</h4>
          <el-table :data="detail.attributes" size="small" border>
            <el-table-column prop="name" label="属性名" />
            <el-table-column prop="value" label="值" />
            <el-table-column prop="type" label="类型" width="100">
              <template #default="{ row }">{{ row.type || '-' }}</template>
            </el-table-column>
          </el-table>
        </div>
        <div v-else class="attr-empty">暂无属性</div>
      </div>
      <template #footer>
        <div class="drawer-footer">
          <el-button :loading="expanding" @click="expandFromEntity(centerEntityId)">以该实体为中心展开</el-button>
          <el-button type="primary" @click="detailDrawer.visible = false">关闭</el-button>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, nextTick, onMounted, onUnmounted } from 'vue'
import G6, { type GraphData, type GraphOptions, type IG6GraphEvent, type NodeConfig, type EdgeConfig } from '@antv/g6'
import { Search, Refresh } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { listKnowledge, listEntities, getEntity, getEntityGraph, searchEntities } from '@/api/graph'
import type { KnowledgeBaseItem, GraphEntityNode, TripleItem, EntityGraphData } from '@/types/graph'
import type { EntityAttributeItem } from '@/types/extraction'

type Mode = 'search' | 'browse'

interface GraphNodeModel extends NodeConfig {
  tag?: string | null
  entity?: GraphEntityNode | null
}

const knowledgeBases = ref<KnowledgeBaseItem[]>([])
const knowledgeId = ref('')
const keyword = ref('')
const depth = ref(2)
const mode = ref<Mode>('search')
const searching = ref(false)
const entitiesLoading = ref(false)
const graphLoading = ref(false)
const loading = ref(false)
const entities = ref<GraphEntityNode[]>([])
const totalEntities = ref(0)
const centerEntityId = ref('')
const hasGraph = ref(false)
const legendItems = ref<{ tag: string; color: string }[]>([])

const detailDrawer = reactive({ visible: false, title: '' })
const detail = ref<GraphEntityNode | null>(null)
const expanding = ref(false)

/** 节点 tag → 颜色 调色板（稳定映射） */
const PALETTE = ['#5B8FF9', '#61DDAA', '#65789B', '#F6BD16', '#7262FD', '#78D3F8', '#9661BC', '#F6903D', '#008685', '#F08BB4']
const tagColorMap = new Map<string, string>()
function colorForTag(tag: string | null | undefined): string {
  const t = (tag || '').trim() || '未知'
  if (!tagColorMap.has(t)) {
    tagColorMap.set(t, PALETTE[tagColorMap.size % PALETTE.length])
  }
  return tagColorMap.get(t) || '#5B8FF9'
}

function tagStyle(tag: string) {
  return { color: colorForTag(tag), borderColor: colorForTag(tag), background: colorForTag(tag) + '22' }
}

const graphContainerRef = ref<HTMLDivElement | null>(null)
let graph: InstanceType<typeof G6.Graph> | null = null

async function loadKnowledge() {
  loading.value = true
  try {
    const res = await listKnowledge(1, 100)
    knowledgeBases.value = res.items || []
    if (!knowledgeId.value && knowledgeBases.value.length) {
      knowledgeId.value = String(knowledgeBases.value[0].id)
      if (mode.value === 'browse') await loadEntities()
    }
  } catch (e) {
    /* 错误已由 http 拦截器提示 */
  } finally {
    loading.value = false
  }
}

function onKnowledgeChange() {
  clearGraph()
  if (mode.value === 'browse') loadEntities()
}

async function refreshKnowledge() {
  await loadKnowledge()
  ElMessage.success('知识库已刷新')
}

/* ---------- 搜索模式 ---------- */
async function doSearch() {
  if (!knowledgeId.value) {
    ElMessage.warning('请先选择知识库')
    return
  }
  const k = keyword.value.trim()
  if (!k) {
    ElMessage.warning('请输入要搜索的实体关键词')
    return
  }
  searching.value = true
  try {
    const resp = await searchEntities(knowledgeId.value, { entities: [k], depth: depth.value, top_k: 50 })
    renderSearchGraph(resp.triples || [])
    if (resp.triples && resp.triples.length) {
      ElMessage.success('找到 ' + (resp.total ?? resp.triples.length) + ' 条关系')
    } else {
      ElMessage.info('未找到相关关系')
    }
  } catch (e) {
    clearGraph()
  } finally {
    searching.value = false
  }
}

/** triples → G6 图数据 */
function renderSearchGraph(triples: TripleItem[]) {
  const nodeMap = new Map<string, { id: string; label: string; tag?: string }>()
  const edges: EdgeConfig[] = []
  triples.forEach((t, i) => {
    const fromId = t.from_id || t.from
    const toId = t.to_id || t.to
    if (!nodeMap.has(fromId)) nodeMap.set(fromId, { id: fromId, label: t.from })
    if (!nodeMap.has(toId)) nodeMap.set(toId, { id: toId, label: t.to })
    edges.push({ id: 'e' + i, source: fromId, target: toId, label: t.relation })
  })
  const nodes: GraphNodeModel[] = [...nodeMap.values()].map((n) => ({
    id: n.id,
    label: n.label,
    tag: null,
    entity: null,
    style: { fill: colorForTag(null), stroke: '#fff', lineWidth: 1 },
  }))
  renderGraph({ nodes, edges }, false)
}

/* ---------- 知识库模式 ---------- */
async function loadEntities() {
  if (!knowledgeId.value) return
  entitiesLoading.value = true
  try {
    const res = await listEntities(knowledgeId.value, 1, 100)
    entities.value = res.items || []
    totalEntities.value = res.total ?? entities.value.length
  } catch (e) {
    entities.value = []
  } finally {
    entitiesLoading.value = false
  }
}

/** 以某实体为中心展开子图 */
async function expandFromEntity(entityId: string) {
  if (!knowledgeId.value || !entityId) return
  expanding.value = true
  graphLoading.value = true
  try {
    const resp: EntityGraphData = await getEntityGraph(knowledgeId.value, entityId, depth.value)
    const entitiesList = resp.entities || []
    const relations = resp.relations || []
    const nodes: GraphNodeModel[] = entitiesList.map((e) => ({
      id: e.entity_id,
      label: e.entity_name,
      tag: e.tag,
      entity: e,
      style: { fill: colorForTag(e.tag), stroke: '#fff', lineWidth: 1 },
    }))
    const edges: EdgeConfig[] = relations.map((r, i) => ({
      id: r.relation_id || 'rel' + i,
      source: r.from,
      target: r.to,
      label: r.relation,
    }))
    centerEntityId.value = entityId
    renderGraph({ nodes, edges }, true)
    buildLegend(entitiesList.map((e) => e.tag))
    if (!entitiesList.length && !relations.length) {
      ElMessage.info('该实体暂无关联关系')
    }
  } catch (e) {
    /* 已提示 */
  } finally {
    expanding.value = false
    graphLoading.value = false
  }
}

function buildLegend(tags: Array<string | null | undefined>) {
  const set = new Map<string, string>()
  tags.forEach((t) => {
    const key = (t || '').trim() || '未知'
    if (!set.has(key)) set.set(key, colorForTag(t))
  })
  legendItems.value = [...set.entries()].map(([tag, color]) => ({ tag, color }))
}

/* ---------- G6 渲染 ---------- */
async function renderGraph(data: GraphData, fitView: boolean) {
  if (!graphContainerRef.value) return
  await nextTick()
  const container = graphContainerRef.value
  if (!container || !container.clientWidth || !container.clientHeight) return
  hasGraph.value = true
  try {
    if (!graph) {
      const options: GraphOptions = {
        container,
        width: container.clientWidth,
        height: container.clientHeight,
        renderer: 'canvas',
        fitView: true,
        fitCenter: true,
        layout: {
          type: 'force',
          linkDistance: 120,
          nodeStrength: 80,
          edgeStrength: 0.6,
          preventOverlap: true,
          nodeSize: 40,
          alphaDecay: 0.05,
        },
        defaultNode: {
          type: 'circle',
          size: 36,
          style: { fill: '#5B8FF9', stroke: '#fff', lineWidth: 1 },
          labelCfg: {
            style: { fill: '#333', fontSize: 12 },
          },
        },
        defaultEdge: {
          type: 'line',
          style: { stroke: '#9ca6b5', lineWidth: 1 },
          labelCfg: {
            autoRotate: true,
            style: { fill: '#606266', fontSize: 11, background: { fill: '#ffffff', padding: [2, 4], radius: 2 } },
          },
        },
        modes: {
          default: ['drag-canvas', 'zoom-canvas', 'drag-node'],
        },
      }
      graph = new G6.Graph(options)
      graph.on('node:click', (e: IG6GraphEvent) => {
        const model = e.item ? (e.item.getModel() as GraphNodeModel) : null
        if (!model) return
        const entityId = model.entity ? model.entity.entity_id : model.id
        openDetail(entityId)
      })
    }
    graph.changeData(data)
    if (fitView) {
      graph.fitView([20, 20, 20, 20], { onlyOutOfViewPort: true }, false)
    }
    graph.render()
  } catch (err) {
    console.error('[GraphView] G6 渲染失败:', err)
    ElMessage.error('图谱渲染失败，请重试')
    hasGraph.value = false
  }
}

function clearGraph() {
  hasGraph.value = false
  legendItems.value = []
  if (graph) {
    try {
      graph.changeData({ nodes: [], edges: [] })
      graph.render()
    } catch (e) {
      /* 忽略 */
    }
  }
}

/* ---------- 详情抽屉 ---------- */
async function openDetail(entityId: string) {
  if (!knowledgeId.value) return
  try {
    const entity = await getEntity(knowledgeId.value, entityId)
    detail.value = entity
    centerEntityId.value = entity.entity_id
    detailDrawer.title = entity.entity_name || '实体详情'
    detailDrawer.visible = true
  } catch (e) {
    /* 已提示 */
  }
}

function onDrawerClosed() {
  detail.value = null
}

onMounted(() => {
  loadKnowledge()
})

onUnmounted(() => {
  if (graph) {
    try {
      graph.destroy()
    } catch (e) {
      /* 忽略 */
    }
    graph = null
  }
})
</script>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.depth-wrap {
  display: flex;
  align-items: center;
  gap: 4px;
}
.depth-wrap .label {
  font-size: 13px;
  color: #606266;
}
.entity-panel {
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 8px 12px;
  margin-bottom: 12px;
  max-height: 220px;
  overflow: hidden;
}
.panel-title {
  font-size: 13px;
  color: #909399;
  margin-bottom: 6px;
}
.entity-scroll {
  max-height: 170px;
}
.entity-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 10px;
  border-radius: 4px;
  cursor: pointer;
  transition: background 0.15s;
}
.entity-item:hover {
  background: #f5f7fa;
}
.entity-item.active {
  background: #ecf5ff;
}
.entity-name {
  font-size: 13px;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.entity-empty {
  padding: 12px 0;
  text-align: center;
  color: #909399;
  font-size: 13px;
}
.graph-area {
  position: relative;
}
.legend {
  position: absolute;
  top: 10px;
  left: 10px;
  z-index: 10;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 8px 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  max-width: 60%;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}
.legend-title {
  width: 100%;
  font-size: 12px;
  color: #909399;
  margin-bottom: 2px;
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
  display: inline-block;
}
.graph-container {
  height: 560px;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  overflow: hidden;
  background: #fafbfc;
}
.detail-body {
  padding: 4px 0;
}
.fragment {
  font-size: 13px;
  color: #606266;
  line-height: 1.6;
  max-height: 140px;
  overflow-y: auto;
}
.synonyms {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.attr-section {
  margin-top: 16px;
}
.section-title {
  margin: 0 0 8px;
  font-size: 14px;
  color: #303133;
}
.attr-empty {
  margin-top: 12px;
  color: #909399;
  font-size: 13px;
}
.drawer-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>