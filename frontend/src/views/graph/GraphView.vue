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
          <el-radio-button value="preview">实例预览</el-radio-button>
          <el-radio-button value="explore">图谱探索</el-radio-button>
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

      <!-- 实例预览模式：关系类型筛选 + 实例图 -->
      <div v-if="mode === 'preview'" class="preview-panel">
        <div class="preview-filters">
          <el-select v-model="previewRelType" placeholder="关系类型（全部）" clearable filterable style="width: 180px" @change="loadPreview(1)">
            <el-option v-for="s in previewStats" :key="s.rel_type" :value="s.rel_type" :label="`${s.rel_type} (${s.count})`" />
          </el-select>
          <el-select v-model="previewFromType" placeholder="源类型（全部）" clearable filterable style="width: 150px" @change="loadPreview(1)">
            <el-option v-for="t in previewEntityTypes" :key="t" :value="t" :label="t" />
          </el-select>
          <el-select v-model="previewToType" placeholder="目标类型（全部）" clearable filterable style="width: 150px" @change="loadPreview(1)">
            <el-option v-for="t in previewEntityTypes" :key="t" :value="t" :label="t" />
          </el-select>
          <el-input v-model="previewKeyword" placeholder="实体名关键字" clearable style="width: 160px" @keyup.enter="loadPreview(1)" @clear="loadPreview(1)" />
          <el-button type="primary" size="small" :icon="Search" :loading="previewLoading" @click="loadPreview(1)">查询</el-button>
          <el-button size="small" @click="loadPreviewStats">刷新统计</el-button>
        </div>
        <div class="preview-result">
          <span class="text-secondary">共 {{ previewTotal }} 条实例关系</span>
        </div>
        <div v-if="hasPreviewGraph" class="graph-area">
          <div class="legend">
            <div class="legend-title">图例（按实体类型）</div>
            <div v-for="item in previewLegendItems" :key="item.tag" class="legend-item">
              <span class="legend-dot" :style="{ background: item.color }"></span>
              <span>{{ item.tag }}</span>
            </div>
            <div v-if="!previewLegendItems.length" class="legend-item">
              <span class="legend-dot" style="background: #409eff"></span>
              <span>未知类型</span>
            </div>
          </div>
          <div ref="previewGraphRef" class="graph-container" v-loading="previewLoading"></div>
        </div>
        <EmptyState v-else-if="!previewLoading" description="暂无实例关系数据，请调整筛选条件" />
        <div class="preview-pagination">
          <el-pagination
            :current-page="previewPage"
            :page-size="previewPageSize"
            :total="previewTotal"
            :page-sizes="[10, 20, 50, 100]"
            layout="total, sizes, prev, pager, next, jumper"
            @current-change="loadPreview"
            @size-change="onPreviewSizeChange"
          />
        </div>
      </div>

      <!-- 图谱探索模式：多维度 Neo4j 展示 + 双击下钻 -->
      <div v-if="mode === 'explore'" class="explore-panel">
        <div class="explore-toolbar">
          <el-radio-group v-model="exploreDim" size="small" @change="onExploreDimChange">
            <el-radio-button value="link">schema链路</el-radio-button>
            <el-radio-button value="entity">实体</el-radio-button>
            <el-radio-button value="task">抽取任务</el-radio-button>
          </el-radio-group>

          <!-- 链路维度 -->
          <template v-if="exploreDim === 'link'">
            <el-select v-model="exploreLinkCode" filterable placeholder="选择 schema 链路" style="width: 180px" @change="loadExploreByLink">
              <el-option v-for="l in exploreLinks" :key="l.link_code" :value="l.link_code" :label="l.link_name" />
            </el-select>
          </template>

          <!-- 实体维度：搜索 + 结果 -->
          <template v-else-if="exploreDim === 'entity'">
            <el-input v-model="exploreKeyword" placeholder="搜索实体名称" clearable style="width: 180px" @keyup.enter="searchExploreEntities" @clear="searchExploreEntities">
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
            <el-select v-model="exploreEntityId" filterable placeholder="选择搜索结果实体" style="width: 200px" :loading="exploreSearching" @change="loadExploreByEntity">
              <el-option v-for="n in exploreSearchResults" :key="n.id" :value="n.id" :label="`${n.name}（${n.type || '未知'}）`" />
            </el-select>
            <el-button size="small" type="primary" :icon="Search" @click="searchExploreEntities">搜索</el-button>
          </template>

          <!-- 任务维度 -->
          <template v-else>
            <el-select v-model="exploreTaskFileId" filterable placeholder="选择文件（抽取任务）" style="width: 200px" @change="loadExploreByTask">
              <el-option v-for="f in exploreFiles" :key="f.file_id" :value="f.file_id" :label="f.file_name" />
            </el-select>
          </template>

          <span v-if="exploreDimTitle" class="explore-title">{{ exploreDimTitle }}</span>
          <div class="flex-1" />
          <el-button size="small" :icon="Refresh" @click="reloadExplore">重置</el-button>
        </div>

        <div v-if="hasExploreGraph" class="graph-area">
          <div class="legend">
            <div class="legend-title">图例（按类型）</div>
            <div v-for="item in exploreLegendItems" :key="item.tag" class="legend-item">
              <span class="legend-dot" :style="{ background: item.color }"></span>
              <span>{{ item.tag }}</span>
            </div>
            <div v-if="!exploreLegendItems.length" class="legend-item">
              <span class="legend-dot" style="background: #409eff"></span>
              <span>未知类型</span>
            </div>
          </div>
          <div ref="exploreGraphRef" class="graph-container" v-loading="exploreLoading"></div>
          <div class="explore-hint">双击图中实体节点可继续向下探索</div>
        </div>
        <EmptyState v-else-if="!exploreLoading && exploreDimLoaded" description="当前维度暂无图谱实例数据" />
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
import { ref, reactive, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { Network, type Edge as VisEdge, type Node as VisNode, type Options as VisOptions } from 'vis-network/standalone'
import { Search, Refresh } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import {
  listKnowledge, listEntities, getEntity, getEntityGraph, searchEntities, getRelationPreviewStats, getRelationPreview,
  getNeo4jGraphByLink, searchNeo4jEntities, getNeo4jGraphByEntity, getNeo4jGraphByTask, expandNeo4jEntity,
} from '@/api/graph'
import { listLinks } from '@/api/schema'
import { listFiles } from '@/api/file'
import type { KnowledgeBaseItem, GraphEntityNode, TripleItem, EntityGraphData, RelationPreviewItem, Neo4jNode, Neo4jRel, Neo4jGraphData } from '@/types/graph'
import type { EntityAttributeItem } from '@/types/extraction'
import type { LinkResp } from '@/types/schema'
import type { FileListResp } from '@/types/file'

type Mode = 'search' | 'browse' | 'preview' | 'explore'

interface GraphNodeModel extends VisNode {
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

/* ---------- 实例预览状态 ---------- */
const previewStats = ref<{ rel_type: string; count: number }[]>([])
const previewRelType = ref('')
const previewFromType = ref('')
const previewToType = ref('')
const previewKeyword = ref('')
const previewPage = ref(1)
const previewPageSize = ref(20)
const previewTotal = ref(0)
const previewLoading = ref(false)
const previewItems = ref<RelationPreviewItem[]>([])
const previewEntityTypes = ref<string[]>([])
const previewLegendItems = ref<{ tag: string; color: string }[]>([])
const hasPreviewGraph = ref(false)
const previewGraphRef = ref<HTMLDivElement | null>(null)
let previewNetwork: Network | null = null

/* ---------- 图谱探索状态（多维度 Neo4j） ---------- */
const exploreDim = ref<'link' | 'entity' | 'task'>('link')
const exploreDimLoaded = ref(false)
const exploreDimTitle = ref('')
const exploreLoading = ref(false)
const exploreLinks = ref<LinkResp[]>([])
const exploreFiles = ref<FileListResp[]>([])
const exploreLinkCode = ref('')
const exploreKeyword = ref('')
const exploreEntityId = ref('')
const exploreSearchResults = ref<Neo4jNode[]>([])
const exploreSearching = ref(false)
const exploreTaskFileId = ref('')
const hasExploreGraph = ref(false)
const exploreLegendItems = ref<{ tag: string; color: string }[]>([])
const exploreGraphRef = ref<HTMLDivElement | null>(null)
let exploreNetwork: Network | null = null
// 增量合并缓存（当前已展示的节点/关系）
const exploreNodesCache = ref<Neo4jNode[]>([])
const exploreRelsCache = ref<Neo4jRel[]>([])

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
let network: Network | null = null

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
  clearPreviewGraph()
  if (mode.value === 'browse') loadEntities()
  if (mode.value === 'preview') {
    loadPreviewStats()
    loadPreviewEntityTypes()
    loadPreview(1)
  }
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

/** triples → vis-network 图数据（有向边 + 自关联支持） */
function renderSearchGraph(triples: TripleItem[]) {
  const nodeMap = new Map<string, { id: string; label: string; tag?: string }>()
  const edges: VisEdge[] = []
  triples.forEach((t, i) => {
    const fromId = t.from_id || t.from
    const toId = t.to_id || t.to
    if (!nodeMap.has(fromId)) nodeMap.set(fromId, { id: fromId, label: t.from })
    if (!nodeMap.has(toId)) nodeMap.set(toId, { id: toId, label: t.to })
    edges.push({
      id: 'e' + i,
      from: fromId,
      to: toId,
      label: t.relation,
      arrows: { to: { enabled: true, scaleFactor: 0.7 } },
      font: { color: '#606266', size: 12, face: 'Microsoft YaHei', strokeWidth: 0, background: '#ffffff' },
      color: { color: '#9ca6b5', highlight: '#f56c6c' },
      smooth: { enabled: true, type: 'dynamic', roundness: 0.5 },
      selfReferenceSize: 28,
    })
  })
  const nodes: GraphNodeModel[] = [...nodeMap.values()].map((n) => ({
    id: n.id,
    label: n.label,
    tag: null,
    entity: null,
    color: { background: colorForTag(null), border: '#fff', highlight: { background: '#f56c6c', border: '#f56c6c' } },
    font: { color: '#fff', size: 13, face: 'Microsoft YaHei' },
    shape: 'box',
    margin: { top: 6, bottom: 6, left: 8, right: 8 },
    widthConstraint: { maximum: 140 },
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
      color: { background: colorForTag(e.tag), border: '#fff', highlight: { background: '#f56c6c', border: '#f56c6c' } },
      font: { color: '#fff', size: 13, face: 'Microsoft YaHei' },
      shape: 'box',
      margin: { top: 6, bottom: 6, left: 8, right: 8 },
      widthConstraint: { maximum: 140 },
    }))
    const edges: VisEdge[] = relations.map((r, i) => ({
      id: r.relation_id || 'rel' + i,
      from: r.from,
      to: r.to,
      label: r.relation,
      arrows: { to: { enabled: true, scaleFactor: 0.7 } },
      font: { color: '#606266', size: 12, face: 'Microsoft YaHei', strokeWidth: 0, background: '#ffffff' },
      color: { color: '#9ca6b5', highlight: '#f56c6c' },
      smooth: { enabled: true, type: 'dynamic', roundness: 0.5 },
      selfReferenceSize: 28,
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

/* ---------- 实例预览模式 ---------- */
async function loadPreviewStats() {
  try {
    const res = await getRelationPreviewStats()
    previewStats.value = res.items || []
  } catch (e) {
    previewStats.value = []
  }
}

function onPreviewSizeChange(size: number) {
  previewPageSize.value = size
  previewPage.value = 1
  loadPreview(1)
}

function onPreviewModeChange() {
  // 切到实例预览时：加载统计 + 实体类型 + 首批数据
  if (mode.value === 'preview') {
    loadPreviewStats()
    loadPreviewEntityTypes()
    loadPreview(1)
  }
}

async function loadPreviewEntityTypes() {
  if (!knowledgeId.value) return
  try {
    const res = await listEntities(knowledgeId.value, 1, 200)
    const types = new Set<string>()
    ;(res.items || []).forEach((e) => {
      if (e.tag) types.add(e.tag)
    })
    previewEntityTypes.value = [...types]
  } catch (e) {
    previewEntityTypes.value = []
  }
}

async function loadPreview(page?: number) {
  const p = page || previewPage.value
  if (!knowledgeId.value && mode.value === 'preview') {
    ElMessage.warning('请先选择知识库')
    return
  }
  previewLoading.value = true
  try {
    const res = await getRelationPreview({
      rel_type: previewRelType.value || null,
      from_type: previewFromType.value || null,
      to_type: previewToType.value || null,
      keyword: previewKeyword.value || null,
      page: p,
      page_size: previewPageSize.value,
    })
    previewItems.value = res.items || []
    previewTotal.value = res.total || 0
    previewPage.value = res.page || p
    renderPreviewGraph(previewItems.value)
  } catch (e) {
    clearPreviewGraph()
  } finally {
    previewLoading.value = false
  }
}

/** 实例三元组 → vis-network 图数据（节点=实例实体，边=relation 有向边） */
async function renderPreviewGraph(items: RelationPreviewItem[]) {
  const nodeMap = new Map<string, { id: string; label: string; tag: string | null }>()
  const edges: VisEdge[] = []
  items.forEach((t, i) => {
    if (!nodeMap.has(t.from_id)) nodeMap.set(t.from_id, { id: t.from_id, label: t.from_name, tag: t.from_type })
    if (!nodeMap.has(t.to_id)) nodeMap.set(t.to_id, { id: t.to_id, label: t.to_name, tag: t.to_type })
    edges.push({
      id: 'pre' + i,
      from: t.from_id,
      to: t.to_id,
      label: t.relation,
      arrows: { to: { enabled: true, scaleFactor: 0.7 } },
      font: { color: '#606266', size: 12, face: 'Microsoft YaHei', strokeWidth: 0, background: '#ffffff' },
      color: { color: '#9ca6b5', highlight: '#f56c6c' },
      smooth: { enabled: true, type: 'dynamic', roundness: 0.5 },
      selfReferenceSize: 28,
    })
  })
  const nodes: GraphNodeModel[] = [...nodeMap.values()].map((n) => ({
    id: n.id,
    label: n.label,
    tag: n.tag,
    entity: null,
    color: { background: colorForTag(n.tag), border: '#fff', highlight: { background: '#f56c6c', border: '#f56c6c' } },
    font: { color: '#fff', size: 13, face: 'Microsoft YaHei' },
    shape: 'box',
    margin: { top: 6, bottom: 6, left: 8, right: 8 },
    widthConstraint: { maximum: 140 },
  }))
  const hasData = nodes.length > 0
  hasPreviewGraph.value = hasData
  if (!hasData) return
  const tags = [...nodeMap.values()].map((n) => n.tag)
  buildPreviewLegend(tags)
  await nextTick()
  const container = previewGraphRef.value
  if (!container) return
  try {
    if (!previewNetwork) {
      const options: VisOptions = {
        autoResize: true,
        layout: { improvedLayout: true },
        physics: {
          stabilization: { iterations: 150 },
          forceAtlas2Based: { gravitationalConstant: -60, centralGravity: 0.03, springLength: 120, springConstant: 0.08, avoidOverlap: 1 },
        },
        interaction: { hover: true, tooltipDelay: 150, dragNodes: true, dragView: true, zoomView: true },
        nodes: { shape: 'box', font: { face: 'Microsoft YaHei' } },
      }
      previewNetwork = new Network(container, { nodes, edges }, options)
      previewNetwork.on('click', (params) => {
        if (params.nodes && params.nodes.length) {
          openDetail(String(params.nodes[0]))
        }
      })
      previewNetwork.on('dragEnd', () => {
        previewNetwork?.redraw()
      })
    } else {
      previewNetwork.setData({ nodes, edges })
    }
    previewNetwork.fit()
  } catch (err) {
    console.error('[GraphView] 实例预览渲染失败:', err)
    hasPreviewGraph.value = false
  }
}

function buildPreviewLegend(tags: Array<string | null | undefined>) {
  const set = new Map<string, string>()
  tags.forEach((t) => {
    const key = (t || '').trim() || '未知'
    if (!set.has(key)) set.set(key, colorForTag(t))
  })
  previewLegendItems.value = [...set.entries()].map(([tag, color]) => ({ tag, color }))
}

function clearPreviewGraph() {
  hasPreviewGraph.value = false
  previewLegendItems.value = []
  if (previewNetwork) {
    try {
      previewNetwork.setData({ nodes: [], edges: [] })
    } catch (e) { /* 忽略 */ }
  }
}

function destroyPreviewGraph() {
  if (previewNetwork) {
    try { previewNetwork.destroy() } catch (e) { /* 忽略 */ }
    previewNetwork = null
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

/* ---------- vis-network 渲染（主图：搜索/知识库模式） ---------- */
async function renderGraph(data: { nodes: GraphNodeModel[]; edges: VisEdge[] }, fitView: boolean) {
  if (!graphContainerRef.value) return
  await nextTick()
  const container = graphContainerRef.value
  if (!container || !container.clientWidth || !container.clientHeight) return
  hasGraph.value = true
  try {
    if (!network) {
      const options: VisOptions = {
        autoResize: true,
        layout: { improvedLayout: true },
        physics: {
          stabilization: { iterations: 150 },
          forceAtlas2Based: { gravitationalConstant: -60, centralGravity: 0.03, springLength: 120, springConstant: 0.08, avoidOverlap: 1 },
        },
        interaction: { hover: true, tooltipDelay: 150, dragNodes: true, dragView: true, zoomView: true },
        nodes: { shape: 'box', font: { face: 'Microsoft YaHei' } },
      }
      network = new Network(container, data, options)
      network.on('click', (params) => {
        if (params.nodes && params.nodes.length) {
          const nodeId = String(params.nodes[0])
          const node = data.nodes.find((n) => n.id === nodeId)
          const entityId = node && node.entity ? node.entity.entity_id : nodeId
          openDetail(entityId)
        }
      })
      network.on('dragEnd', () => {
        network?.redraw()
      })
    } else {
      network.setData(data)
    }
    if (fitView) {
      network.fit()
    }
  } catch (err) {
    console.error('[GraphView] vis-network 渲染失败:', err)
    ElMessage.error('图谱渲染失败，请重试')
    hasGraph.value = false
  }
}

/* ---------- 图谱探索（多维度 Neo4j） ---------- */

async function loadExploreOptions() {
  try {
    const [linkRes, fileRes] = await Promise.all([listLinks(), listFiles({ page: 1, page_size: 100 })])
    exploreLinks.value = linkRes.links || []
    exploreFiles.value = fileRes.items || []
  } catch { /* 已提示 */ }
}

function onExploreDimChange() {
  clearExploreGraph()
  exploreDimLoaded.value = false
  exploreDimTitle.value = ''
}

async function reloadExplore() {
  if (exploreDim.value === 'link') await loadExploreByLink(exploreLinkCode.value)
  else if (exploreDim.value === 'entity') await loadExploreByEntity(exploreEntityId.value)
  else await loadExploreByTask(exploreTaskFileId.value)
}

async function loadExploreByLink(linkCode?: string) {
  if (!linkCode) return
  exploreLoading.value = true
  try {
    const data = await getNeo4jGraphByLink(linkCode)
    exploreDimTitle.value = `链路：${data.link_name || linkCode}`
    applyExploreData(data, false)
  } catch { /* 已提示 */ } finally {
    exploreLoading.value = false
    exploreDimLoaded.value = true
  }
}

async function searchExploreEntities() {
  const kw = exploreKeyword.value.trim()
  if (!kw) {
    ElMessage.warning('请输入实体关键词')
    return
  }
  exploreSearching.value = true
  try {
    const res = await searchNeo4jEntities(kw, 20)
    exploreSearchResults.value = res.items || []
    if (!exploreSearchResults.value.length) {
      ElMessage.info('未找到匹配实体')
      clearExploreGraph()
    }
  } catch { /* 已提示 */ } finally {
    exploreSearching.value = false
  }
}

async function loadExploreByEntity(entityId?: string) {
  if (!entityId) return
  exploreLoading.value = true
  try {
    const data = await getNeo4jGraphByEntity(entityId, 1)
    const node = exploreSearchResults.value.find((n) => n.id === entityId)
    exploreDimTitle.value = `实体：${node ? node.name : entityId}`
    applyExploreData(data, false)
  } catch { /* 已提示 */ } finally {
    exploreLoading.value = false
    exploreDimLoaded.value = true
  }
}

async function loadExploreByTask(fileId?: string) {
  if (!fileId) return
  exploreLoading.value = true
  try {
    const data = await getNeo4jGraphByTask(fileId)
    exploreDimTitle.value = `抽取任务：${data.file_name || fileId}`
    applyExploreData(data, false)
  } catch { /* 已提示 */ } finally {
    exploreLoading.value = false
    exploreDimLoaded.value = true
  }
}

/** 双击下钻：增量展开实体 1 跳邻域 */
async function expandExploreEntity(entityId: string) {
  exploreLoading.value = true
  try {
    const data = await expandNeo4jEntity(entityId)
    applyExploreData(data, true)
  } catch { /* 已提示 */ } finally {
    exploreLoading.value = false
  }
}

/** 将 Neo4j 图数据应用渲染；增量时合并到现有缓存 */
function applyExploreData(data: Neo4jGraphData, incremental: boolean) {
  const nodes = data.entities || []
  const rels = data.relations || []
  if (!incremental) {
    exploreNodesCache.value = nodes
    exploreRelsCache.value = rels
  } else {
    const nodeMap = new Map(exploreNodesCache.value.map((n) => [n.id, n]))
    nodes.forEach((n) => nodeMap.set(n.id, n))
    exploreNodesCache.value = [...nodeMap.values()]
    const relKey = (r: Neo4jRel) => `${r.from}->${r.relation}->${r.to}`
    const relMap = new Map(exploreRelsCache.value.map((r) => [relKey(r), r]))
    rels.forEach((r) => relMap.set(relKey(r), r))
    exploreRelsCache.value = [...relMap.values()]
  }
  if (!exploreNodesCache.value.length && !exploreRelsCache.value.length) {
    clearExploreGraph()
    return
  }
  renderExploreGraph(exploreNodesCache.value, exploreRelsCache.value)
  if (incremental) {
    exploreNetwork?.fit()
  }
}

/** 渲染 Neo4j 拓扑图 */
async function renderExploreGraph(nodes: Neo4jNode[], rels: Neo4jRel[]) {
  // 先让容器渲染（v-if 基于 hasExploreGraph），再取 ref
  hasExploreGraph.value = true
  await nextTick()
  const container = exploreGraphRef.value
  if (!container) return
  // 容器尚未布局时等待下一帧再初始化（vis-network 需要可见容器）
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
  exploreLegendItems.value = tags.map((t) => ({ tag: t, color: colorForTag(t) }))
  try {
    if (!exploreNetwork) {
      const options: VisOptions = {
        autoResize: true,
        layout: { improvedLayout: true },
        physics: {
          stabilization: { iterations: 150 },
          forceAtlas2Based: {
            gravitationalConstant: -80,
            centralGravity: 0.02,
            springLength: 180,
            springConstant: 0.08,
            avoidOverlap: 1,
          },
        },
        interaction: { hover: true, tooltipDelay: 150, dragNodes: true, dragView: true, zoomView: true },
        nodes: { shape: 'box', font: { face: 'Microsoft YaHei' } },
      }
      exploreNetwork = new Network(container, { nodes: visNodes, edges: visEdges }, options)
      exploreNetwork.on('doubleClick', (params) => {
        if (params.nodes && params.nodes.length) {
          const nodeId = String(params.nodes[0])
          expandExploreEntity(nodeId)
        }
      })
      exploreNetwork.on('dragEnd', () => exploreNetwork?.redraw())
    } else {
      exploreNetwork.setData({ nodes: visNodes, edges: visEdges })
    }
    exploreNetwork.fit()
  } catch (err) {
    console.error('[GraphView] explore 渲染失败:', err)
    hasExploreGraph.value = false
  }
}

function clearExploreGraph() {
  hasExploreGraph.value = false
  exploreLegendItems.value = []
  exploreNodesCache.value = []
  exploreRelsCache.value = []
  exploreDimTitle.value = ''
  if (exploreNetwork) {
    try {
      exploreNetwork.setData({ nodes: [], edges: [] })
    } catch (e) { /* 忽略 */ }
  }
}

function destroyExploreGraph() {
  if (exploreNetwork) {
    try { exploreNetwork.destroy() } catch (e) { /* 忽略 */ }
    exploreNetwork = null
  }
}

function clearGraph() {
  hasGraph.value = false
  legendItems.value = []
  if (network) {
    try {
      network.setData({ nodes: [], edges: [] })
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

watch(mode, (v) => {
  if (v === 'preview') onPreviewModeChange()
  else clearPreviewGraph()
  if (v === 'explore') {
    if (!exploreLinks.value.length || !exploreFiles.value.length) loadExploreOptions()
    if (exploreDim.value === 'link' && exploreLinkCode.value) loadExploreByLink(exploreLinkCode.value)
  } else {
    clearExploreGraph()
  }
})

onMounted(() => {
  loadKnowledge()
  loadExploreOptions()
})

onUnmounted(() => {
  if (network) {
    try {
      network.destroy()
    } catch (e) {
      /* 忽略 */
    }
    network = null
  }
  destroyPreviewGraph()
  destroyExploreGraph()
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
.preview-panel {
  margin-bottom: 12px;
}
.preview-filters {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.preview-result {
  font-size: 13px;
  color: #909399;
  margin-bottom: 10px;
}
.preview-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.explore-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.explore-title {
  font-size: 13px;
  color: #409eff;
  font-weight: 500;
}
.explore-hint {
  margin-top: 8px;
  font-size: 12px;
  color: #909399;
}
.flex-1 {
  flex: 1;
}
</style>