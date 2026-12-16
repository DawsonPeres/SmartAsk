<template>
  <div class="page-container">
    <PageHeader title="Schema 管理">
      <el-button :icon="Refresh" @click="loadAll">刷新</el-button>
      <el-button type="primary" :icon="Promotion" @click="openMigrateDialog">执行迁移</el-button>
      <el-button type="success" :icon="Upload" :loading="syncingNeo4j" @click="syncToNeo4j">同步到 Neo4j</el-button>
    </PageHeader>

    <div class="page-card">
      <el-tabs v-model="activeTab">
        <!-- 实体类型 -->
        <el-tab-pane label="实体类型" name="entity">
          <div class="tab-toolbar">
            <el-button type="primary" :icon="Plus" @click="openEntityDialog('create')">新增实体类型</el-button>
          </div>
          <el-table :data="entityTypes" v-loading="loading" border>
            <el-table-column prop="type_name" label="类型名称" min-width="140" />
            <el-table-column prop="type_code" label="类型编码" min-width="120">
              <template #default="{ row }">{{ row.type_code || '-' }}</template>
            </el-table-column>
            <el-table-column prop="description" label="描述" min-width="180">
              <template #default="{ row }">
                <span class="text-secondary">{{ row.description || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="属性数量" width="90" align="center">
              <template #default="{ row }">{{ (row.attributes || []).length }}</template>
            </el-table-column>
            <el-table-column label="来源" width="90" align="center">
              <template #default="{ row }">
                <el-tag v-if="row.source === 'neo4j'" size="small" type="warning">Neo4j</el-tag>
                <el-tag v-else size="small" type="success">数据库</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-tooltip v-if="!row.entity_type_id" :content="NEO4J_TIP" placement="top">
                  <span class="op-disabled">
                    <el-button link type="primary" size="small" disabled>编辑</el-button>
                    <el-button link type="danger" size="small" disabled>删除</el-button>
                  </span>
                </el-tooltip>
                <template v-else>
                  <el-button link type="primary" size="small" @click="openEntityDialog('edit', row)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="removeEntityType(row)">删除</el-button>
                </template>
              </template>
            </el-table-column>
            <template #empty><EmptyState description="暂无实体类型" /></template>
          </el-table>
        </el-tab-pane>

        <!-- 关系类型 -->
        <el-tab-pane label="关系类型" name="relation">
          <div class="tab-toolbar">
            <el-button type="primary" :icon="Plus" @click="openRelationDialog('create')">新增关系类型</el-button>
          </div>
          <el-table :data="relationTypes" v-loading="loading" border>
            <el-table-column prop="relation_name" label="关系名称" min-width="140" />
            <el-table-column prop="relation_code" label="关系编码" min-width="120">
              <template #default="{ row }">{{ row.relation_code || '-' }}</template>
            </el-table-column>
            <el-table-column prop="from_type" label="起始类型" min-width="120">
              <template #default="{ row }">{{ row.from_type || '-' }}</template>
            </el-table-column>
            <el-table-column prop="to_type" label="目标类型" min-width="120">
              <template #default="{ row }">{{ row.to_type || '-' }}</template>
            </el-table-column>
            <el-table-column prop="description" label="描述" min-width="160">
              <template #default="{ row }">
                <span class="text-secondary">{{ row.description || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="来源" width="90" align="center">
              <template #default="{ row }">
                <el-tag v-if="row.source === 'neo4j'" size="small" type="warning">Neo4j</el-tag>
                <el-tag v-else size="small" type="success">数据库</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-tooltip v-if="!row.relation_type_id" :content="NEO4J_TIP" placement="top">
                  <span class="op-disabled">
                    <el-button link type="primary" size="small" disabled>编辑</el-button>
                    <el-button link type="danger" size="small" disabled>删除</el-button>
                  </span>
                </el-tooltip>
                <template v-else>
                  <el-button link type="primary" size="small" @click="openRelationDialog('edit', row)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="removeRelationType(row)">删除</el-button>
                </template>
              </template>
            </el-table-column>
            <template #empty><EmptyState description="暂无关系类型" /></template>
          </el-table>
        </el-tab-pane>

        <!-- 映射规则 -->
        <el-tab-pane label="映射规则" name="mapping">
          <div class="tab-toolbar">
            <el-button type="primary" :icon="Plus" @click="openMappingDialog">新增映射</el-button>
          </div>
          <el-table :data="mappings" v-loading="mappingLoading" border>
            <el-table-column prop="source_table" label="源表" min-width="140" />
            <el-table-column prop="source_field" label="源字段" min-width="120" />
            <el-table-column prop="target_concept" label="目标概念" min-width="120">
              <template #default="{ row }">{{ row.target_concept || '-' }}</template>
            </el-table-column>
            <el-table-column prop="target_property" label="目标属性" min-width="120">
              <template #default="{ row }">{{ row.target_property || '-' }}</template>
            </el-table-column>
            <el-table-column label="映射规则" min-width="180">
              <template #default="{ row }">
                <span class="text-secondary">{{ formatRule(row.mapping_rule) }}</span>
              </template>
            </el-table-column>
            <template #empty><EmptyState description="暂无映射规则" /></template>
          </el-table>
          <div class="pagination-wrap">
            <el-pagination
              :current-page="page"
              :page-size="pageSize"
              :total="total"
              :page-sizes="[10, 20, 50, 100]"
              layout="total, sizes, prev, pager, next, jumper"
              @current-change="handlePageChange"
              @size-change="handleSizeChange"
            />
          </div>
        </el-tab-pane>

        <!-- 链路维护 -->
        <el-tab-pane label="链路维护" name="link">
          <div class="tab-toolbar">
            <el-button type="primary" :icon="Plus" @click="openLinkDialog('create')">新增链路</el-button>
          </div>
          <el-table :data="links" v-loading="linkLoading" border>
            <el-table-column prop="link_name" label="链路名称" min-width="130" />
            <el-table-column prop="link_code" label="链路编码" min-width="140">
              <template #default="{ row }">{{ row.link_code || '-' }}</template>
            </el-table-column>
            <el-table-column label="链路顺序（概念）" min-width="280">
              <template #default="{ row }">
                <div class="link-order-tags">
                  <template v-for="(code, idx) in row.link_order" :key="code">
                    <span class="link-order-item">{{ codeName(code) }}</span>
                    <span v-if="idx < row.link_order.length - 1" class="link-order-arrow">→</span>
                  </template>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="description" label="说明" min-width="160">
              <template #default="{ row }">
                <span class="text-secondary">{{ row.description || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="80" align="center">
              <template #default="{ row }">
                <el-tag :type="row.status === 1 ? 'success' : 'info'" size="small">{{ row.status === 1 ? '启用' : '停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openLinkDialog('edit', row)">编辑</el-button>
                <el-button link type="danger" size="small" @click="removeLink(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty><EmptyState description="暂无链路定义，点击右上角「新增链路」创建" /></template>
          </el-table>
        </el-tab-pane>

        <!-- 关系预览（类型级拓扑图） -->
        <el-tab-pane label="关系预览" name="preview">
          <div class="preview-toolbar">
            <span class="text-secondary">展示实体类型之间的关系定义拓扑（from_type → relation → to_type）</span>
            <el-button size="small" :icon="Refresh" @click="renderSchemaGraph">重新渲染</el-button>
          </div>
          <div v-if="hasSchemaGraph" class="schema-graph-wrap">
            <div class="legend">
              <div class="legend-title">图例</div>
              <div class="legend-item">
                <span class="legend-dot" style="background: #5B8FF9"></span>
                <span>实体类型</span>
              </div>
              <div class="legend-item">
                <span class="legend-dot" style="background: #f08bb4"></span>
                <span>未指定起点的关系</span>
              </div>
              <div class="legend-item">
                <span class="legend-edge"></span>
                <span>关系类型（可点击高亮）</span>
              </div>
            </div>
            <div ref="schemaGraphRef" class="schema-graph-container"></div>
          </div>
          <EmptyState v-else description="暂无关系定义，请先在「关系类型」页签中维护" />
        </el-tab-pane>
      </el-tabs>
    </div>

    <!-- 实体类型新增/编辑弹窗 -->
    <el-dialog v-model="entityDialog.visible" :title="entityDialog.title" width="640px" destroy-on-close>
      <el-form :model="entityForm" label-width="90px" @submit.prevent>
        <el-form-item label="类型名称" required>
          <el-input v-model="entityForm.type_name" placeholder="如：设备" maxlength="50" />
        </el-form-item>
        <el-form-item label="类型编码" required>
          <el-input v-model="entityForm.type_code" placeholder="如：equipment" maxlength="50" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="entityForm.description" type="textarea" :rows="2" placeholder="类型描述" />
        </el-form-item>
        <el-form-item label="属性定义">
          <el-table :data="entityForm.attributes" size="small" border class="attr-table">
            <el-table-column label="属性名" min-width="130">
              <template #default="{ row }">
                <el-input v-model="row.attribute_name" size="small" placeholder="属性名" />
              </template>
            </el-table-column>
            <el-table-column label="类型" width="110">
              <template #default="{ row }">
                <el-select v-model="row.attribute_type" size="small" placeholder="类型">
                  <el-option label="string" value="string" />
                  <el-option label="number" value="number" />
                  <el-option label="boolean" value="boolean" />
                </el-select>
              </template>
            </el-table-column>
            <el-table-column label="必填" width="70" align="center">
              <template #default="{ row }">
                <el-switch v-model="row.required" size="small" />
              </template>
            </el-table-column>
            <el-table-column label="描述" min-width="150">
              <template #default="{ row }">
                <el-input v-model="row.description" size="small" placeholder="属性描述" />
              </template>
            </el-table-column>
            <el-table-column label="" width="60" align="center">
              <template #default="{ $index }">
                <el-button link type="danger" size="small" :icon="Delete" @click="removeAttrRow($index)" />
              </template>
            </el-table-column>
            <template #empty><span class="text-secondary">暂无属性，点击下方按钮添加</span></template>
          </el-table>
          <el-button size="small" :icon="Plus" class="mt-8" @click="addAttrRow">添加属性</el-button>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="entityDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="entityDialog.saving" @click="submitEntityDialog">保存</el-button>
      </template>
    </el-dialog>

    <!-- 关系类型新增/编辑弹窗 -->
    <el-dialog v-model="relationDialog.visible" :title="relationDialog.title" width="520px" destroy-on-close>
      <el-form :model="relationForm" label-width="90px" @submit.prevent>
        <el-form-item label="关系名称" required>
          <el-input v-model="relationForm.relation_name" placeholder="如：位于" maxlength="50" />
        </el-form-item>
        <el-form-item label="关系编码" required>
          <el-input v-model="relationForm.relation_code" placeholder="如：located_at" maxlength="50" />
        </el-form-item>
        <el-form-item label="起始类型" required>
          <el-select v-model="relationForm.from_type" filterable allow-create placeholder="选择或输入实体类型" style="width: 100%">
            <el-option v-for="t in entityTypeNames" :key="t" :value="t" :label="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="目标类型" required>
          <el-select v-model="relationForm.to_type" filterable allow-create placeholder="选择或输入实体类型" style="width: 100%">
            <el-option v-for="t in entityTypeNames" :key="t" :value="t" :label="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="relationForm.description" type="textarea" :rows="2" placeholder="关系描述" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="relationDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="relationDialog.saving" @click="submitRelationDialog">保存</el-button>
      </template>
    </el-dialog>

    <!-- 新增映射弹窗 -->
    <el-dialog v-model="mappingDialog.visible" title="新增映射" width="520px" destroy-on-close>
      <el-form :model="mappingForm" label-width="90px" @submit.prevent>
        <el-form-item label="源表" required>
          <el-input v-model="mappingForm.source_table" placeholder="如：dwd_equipment" maxlength="100" />
        </el-form-item>
        <el-form-item label="源字段" required>
          <el-input v-model="mappingForm.source_field" placeholder="如：equipment_code" maxlength="100" />
        </el-form-item>
        <el-form-item label="目标概念">
          <el-input v-model="mappingForm.target_concept" placeholder="目标概念" maxlength="100" />
        </el-form-item>
        <el-form-item label="目标属性">
          <el-input v-model="mappingForm.target_property" placeholder="目标属性" maxlength="100" />
        </el-form-item>
        <el-form-item label="映射规则">
          <el-input v-model="mappingForm.mapping_rule" type="textarea" :rows="3" placeholder="映射规则表达式" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="mappingDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="mappingDialog.saving" @click="submitMappingDialog">保存</el-button>
      </template>
    </el-dialog>

    <!-- 链路新增/编辑弹窗 -->
    <el-dialog v-model="linkDialog.visible" :title="linkDialog.title" width="620px" destroy-on-close>
      <el-form :model="linkForm" label-width="90px" @submit.prevent>
        <el-form-item label="链路编码" required>
          <el-input v-model="linkForm.link_code" placeholder="如：FAULT_CHAIN" maxlength="64" :disabled="linkDialog.mode === 'edit'" />
        </el-form-item>
        <el-form-item label="链路名称" required>
          <el-input v-model="linkForm.link_name" placeholder="如：故障链路" maxlength="255" />
        </el-form-item>
        <el-form-item label="概念顺序" required>
          <el-select
            v-model="linkForm.link_order"
            multiple
            filterable
            placeholder="从 schema 实体中选择链路概念（按选择顺序排列）"
            style="width: 100%"
          >
            <el-option v-for="e in entityTypes" :key="e.type_code" :value="e.type_code" :label="e.type_name" />
          </el-select>
          <div class="link-order-hint" v-if="linkForm.link_order.length">
            链路顺序：
            <span class="link-order-tags">
              <template v-for="(code, idx) in linkForm.link_order" :key="code">
                <span class="link-order-item">{{ codeName(code) }}</span>
                <span v-if="idx < linkForm.link_order.length - 1" class="link-order-arrow">→</span>
              </template>
            </span>
          </div>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="linkForm.description" type="textarea" :rows="2" placeholder="链路用途说明" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="linkDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="linkDialog.saving" @click="submitLinkDialog">保存</el-button>
      </template>
    </el-dialog>

    <!-- 执行迁移弹窗 -->
    <el-dialog v-model="migrateDialog.visible" title="执行 Schema 迁移" width="560px" destroy-on-close>
      <el-form label-width="90px" @submit.prevent>
        <el-form-item label="迁移脚本">
          <el-input v-model="migrateDialog.script" type="textarea" :rows="6" placeholder="输入 Cypher 迁移脚本，如 V1.0_init.cypher" />
        </el-form-item>
      </el-form>
      <div v-if="migrateResult" class="migrate-result">
        <el-alert type="success" :closable="false">
          <template #title>迁移结果</template>
          <div v-for="(value, key) in migrateResult" :key="key" class="result-row">
            <span class="result-key">{{ key }}</span>:
            <span class="result-value">{{ formatResultValue(value) }}</span>
          </div>
        </el-alert>
      </div>
      <template #footer>
        <el-button @click="migrateDialog.visible = false">关闭</el-button>
        <el-button type="primary" :loading="migrateDialog.saving" @click="submitMigrate">执行迁移</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Delete, Refresh, Promotion, Upload } from '@element-plus/icons-vue'
import { Network, type Edge, type Node as VisNode, type Options as VisOptions } from 'vis-network/standalone'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { usePagination } from '@/composables/usePagination'
import {
  getSchema,
  createEntityType,
  updateEntityType,
  deleteEntityType,
  createRelationType,
  updateRelationType,
  deleteRelationType,
  listMappings,
  createMapping,
  migrateSchema,
  syncSchemaToNeo4j,
  listLinks,
  createLink,
  updateLink,
  deleteLink,
} from '@/api/schema'
import type { EntityTypeResp, RelationTypeResp, SchemaMappingItem, AttributeDef, LinkResp } from '@/types/schema'

const NEO4J_TIP = 'Neo4j 实际标签，需先注册到数据库'

const activeTab = ref('entity')
const loading = ref(false)
const entityTypes = ref<EntityTypeResp[]>([])
const relationTypes = ref<RelationTypeResp[]>([])
const entityTypeNames = computed(() => entityTypes.value.map((t) => t.type_name).filter(Boolean))

/* ---------- 关系预览（类型级拓扑图） ---------- */
const schemaGraphRef = ref<HTMLDivElement | null>(null)
const hasSchemaGraph = ref(false)
let schemaNetwork: Network | null = null
let schemaEdges: Edge[] = []
let schemaNodes: VisNode[] = []
const SCHEMA_PALETTE = ['#5B8FF9', '#61DDAA', '#65789B', '#F6BD16', '#7262FD', '#78D3F8', '#9661BC', '#F6903D', '#008685', '#F08BB4']
const schemaColorMap = new Map<string, string>()
function schemaColorFor(tag: string): string {
  if (!schemaColorMap.has(tag)) schemaColorMap.set(tag, SCHEMA_PALETTE[schemaColorMap.size % SCHEMA_PALETTE.length])
  return schemaColorMap.get(tag) || '#5B8FF9'
}

async function renderSchemaGraph() {
  if (activeTab.value !== 'preview') return
  const types = entityTypes.value
  const rels = relationTypes.value
  if (!rels.length) {
    hasSchemaGraph.value = false
    return
  }
  hasSchemaGraph.value = true
  await nextTick()
  const container = schemaGraphRef.value
  if (!container) return
  const typeSet = new Set(types.map((t) => t.type_name).filter(Boolean))
  rels.forEach((r) => {
    if (r.from_type) typeSet.add(r.from_type)
    if (r.to_type) typeSet.add(r.to_type)
  })
  const nodes: VisNode[] = [...typeSet].map((name) => ({
    id: name,
    label: name,
    shape: 'box' as const,
    color: { background: schemaColorFor(name), border: '#fff', highlight: { background: '#f56c6c', border: '#f56c6c' } },
    font: { color: '#fff', size: 13, face: 'Microsoft YaHei' },
    widthConstraint: { maximum: 160 },
    margin: { top: 8, bottom: 8, left: 10, right: 10 },
  }))
  // 未指定起点/终点的占位节点
  const hasUnbound = rels.some((r) => !r.from_type || !r.to_type)
  if (hasUnbound) {
    if (rels.some((r) => !r.from_type)) {
      nodes.push({ id: '__UNBOUND__', label: '未指定起点', shape: 'box', color: { background: '#f08bb4', border: '#fff', highlight: { background: '#f08bb4', border: '#f08bb4' } }, font: { color: '#fff', size: 12, face: 'Microsoft YaHei' } })
    }
    if (rels.some((r) => !r.to_type)) {
      nodes.push({ id: '__UNBOUND_TO__', label: '未指定终点', shape: 'box', color: { background: '#f08bb4', border: '#fff', highlight: { background: '#f08bb4', border: '#f08bb4' } }, font: { color: '#fff', size: 12, face: 'Microsoft YaHei' } })
    }
  }
  const edges: Edge[] = rels.map((r, i) => ({
    id: 'srel' + i,
    from: r.from_type || '__UNBOUND__',
    to: r.to_type || '__UNBOUND_TO__',
    label: r.relation_name,
    arrows: { to: { enabled: true, scaleFactor: 0.8 } },
    color: { color: '#9ca6b5', highlight: '#f56c6c' },
    font: { color: '#606266', size: 12, face: 'Microsoft YaHei', strokeWidth: 0, background: '#ffffff' },
    smooth: { enabled: true, type: 'dynamic', roundness: 0.5 },
    selfReferenceSize: 32,
  }))
  schemaEdges = edges
  schemaNodes = nodes
  try {
    if (!schemaNetwork) {
      const options: VisOptions = {
        autoResize: true,
        layout: { improvedLayout: true },
        physics: {
          stabilization: { iterations: 150 },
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
      schemaNetwork = new Network(container, { nodes, edges }, options)
      schemaNetwork.on('click', (params) => {
        if (params.nodes && params.nodes.length) {
          highlightSchemaEdges(String(params.nodes[0]))
        } else if (params.edges && params.edges.length) {
          const edgeId = params.edges[0]
          const edge = edges.find((e) => e.id === edgeId)
          const rel = edge ? rels.find((r) => r.relation_name === edge.label) : undefined
          if (rel) {
            ElMessage.info(`${rel.relation_name}（${rel.relation_code || '-'}）：${rel.from_type || '未指定'} → ${rel.to_type || '未指定'}`)
          }
        }
      })
      schemaNetwork.on('dragEnd', () => {
        // 拖动结束后强制重绘，避免残影
        schemaNetwork?.redraw()
      })
    } else {
      schemaNetwork.setData({ nodes, edges })
    }
    schemaNetwork.fit()
  } catch (err) {
    console.error('[SchemaManage] 关系预览渲染失败:', err)
    hasSchemaGraph.value = false
  }
}

function highlightSchemaEdges(nodeId: string) {
  if (!schemaNetwork) return
  const updatedEdges = schemaEdges.map((e) => ({
    ...e,
    color: (e.from === nodeId || e.to === nodeId)
      ? { color: '#f56c6c', highlight: '#f56c6c' }
      : { color: '#e4e7ed', highlight: '#e4e7ed' },
    width: (e.from === nodeId || e.to === nodeId) ? 3 : 1,
  }))
  schemaNetwork.setData({
    nodes: schemaNodes,
    edges: updatedEdges,
  })
  schemaNetwork.redraw()
}

function destroySchemaGraph() {
  if (schemaNetwork) {
    try { schemaNetwork.destroy() } catch (e) { /* 忽略 */ }
    schemaNetwork = null
  }
}

watch(activeTab, (v) => {
  if (v === 'preview') renderSchemaGraph()
  if (v === 'mapping') loadMappings()
  if (v === 'link') loadLinks()
})

async function loadAll() {
  await loadSchema()
  if (activeTab.value === 'mapping') loadMappings()
  if (activeTab.value === 'link') loadLinks()
}

async function loadSchema() {
  loading.value = true
  try {
    const res = await getSchema()
    entityTypes.value = res.entity_types || []
    relationTypes.value = res.relation_types || []
  } catch (e) {
    /* 已提示 */
  } finally {
    loading.value = false
  }
}

/* ---------- 实体类型 CRUD ---------- */
const entityDialog = reactive({ visible: false, title: '新增实体类型', saving: false, mode: 'create' as 'create' | 'edit', id: 0 })
const entityForm = reactive<{ type_name: string; type_code: string; description: string; attributes: AttributeDef[] }>({
  type_name: '',
  type_code: '',
  description: '',
  attributes: [],
})

function openEntityDialog(mode: 'create' | 'edit', row?: EntityTypeResp) {
  entityDialog.mode = mode
  entityDialog.title = mode === 'create' ? '新增实体类型' : '编辑实体类型'
  entityDialog.id = row ? Number(row.entity_type_id) : 0
  if (mode === 'create') {
    entityForm.type_name = ''
    entityForm.type_code = ''
    entityForm.description = ''
    entityForm.attributes = []
  } else if (row) {
    entityForm.type_name = row.type_name || ''
    entityForm.type_code = row.type_code || ''
    entityForm.description = row.description || ''
    entityForm.attributes = (row.attributes || []).map((a) => ({ ...a }))
  }
  entityDialog.visible = true
}

function addAttrRow() {
  entityForm.attributes.push({ attribute_name: '', attribute_type: 'string', required: false, description: '' })
}

function removeAttrRow(index: number) {
  entityForm.attributes.splice(index, 1)
}

async function submitEntityDialog() {
  if (!entityForm.type_name.trim()) {
    ElMessage.warning('请输入类型名称')
    return
  }
  if (!entityForm.type_code.trim()) {
    ElMessage.warning('请输入类型编码')
    return
  }
  entityForm.attributes = entityForm.attributes.filter((a) => a.attribute_name.trim())
  const payload = {
    type_name: entityForm.type_name.trim(),
    type_code: entityForm.type_code.trim(),
    description: entityForm.description.trim() || null,
    attributes: entityForm.attributes.map((a) => ({
      attribute_name: a.attribute_name.trim(),
      attribute_type: a.attribute_type || 'string',
      required: !!a.required,
      description: a.description || null,
    })),
  }
  entityDialog.saving = true
  try {
    if (entityDialog.mode === 'create') {
      await createEntityType(payload)
      ElMessage.success('实体类型已新增')
    } else {
      await updateEntityType(entityDialog.id, payload)
      ElMessage.success('实体类型已更新')
    }
    entityDialog.visible = false
    await loadSchema()
  } catch (e) {
    /* 已提示 */
  } finally {
    entityDialog.saving = false
  }
}

async function removeEntityType(row: EntityTypeResp) {
  if (!row.entity_type_id) return
  try {
    await ElMessageBox.confirm('确定删除实体类型「' + row.type_name + '」吗？', '删除实体类型', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch (e) {
    return
  }
  try {
    await deleteEntityType(Number(row.entity_type_id))
    ElMessage.success('实体类型已删除')
    await loadSchema()
  } catch (e) {
    /* 已提示 */
  }
}

/* ---------- 关系类型 CRUD ---------- */
const relationDialog = reactive({ visible: false, title: '新增关系类型', saving: false, mode: 'create' as 'create' | 'edit', id: 0 })
const relationForm = reactive<{ relation_name: string; relation_code: string; from_type: string; to_type: string; description: string }>({
  relation_name: '',
  relation_code: '',
  from_type: '',
  to_type: '',
  description: '',
})

function openRelationDialog(mode: 'create' | 'edit', row?: RelationTypeResp) {
  relationDialog.mode = mode
  relationDialog.title = mode === 'create' ? '新增关系类型' : '编辑关系类型'
  relationDialog.id = row ? Number(row.relation_type_id) : 0
  if (mode === 'create') {
    relationForm.relation_name = ''
    relationForm.relation_code = ''
    relationForm.from_type = ''
    relationForm.to_type = ''
    relationForm.description = ''
  } else if (row) {
    relationForm.relation_name = row.relation_name || ''
    relationForm.relation_code = row.relation_code || ''
    relationForm.from_type = row.from_type || ''
    relationForm.to_type = row.to_type || ''
    relationForm.description = row.description || ''
  }
  relationDialog.visible = true
}

async function submitRelationDialog() {
  if (!relationForm.relation_name.trim()) {
    ElMessage.warning('请输入关系名称')
    return
  }
  if (!relationForm.relation_code.trim()) {
    ElMessage.warning('请输入关系编码')
    return
  }
  if (!relationForm.from_type.trim() || !relationForm.to_type.trim()) {
    ElMessage.warning('请选择起始类型与目标类型')
    return
  }
  const payload = {
    relation_name: relationForm.relation_name.trim(),
    relation_code: relationForm.relation_code.trim(),
    from_type: relationForm.from_type.trim(),
    to_type: relationForm.to_type.trim(),
    description: relationForm.description.trim() || null,
  }
  relationDialog.saving = true
  try {
    if (relationDialog.mode === 'create') {
      await createRelationType(payload)
      ElMessage.success('关系类型已新增')
    } else {
      await updateRelationType(relationDialog.id, payload)
      ElMessage.success('关系类型已更新')
    }
    relationDialog.visible = false
    await loadSchema()
  } catch (e) {
    /* 已提示 */
  } finally {
    relationDialog.saving = false
  }
}

async function removeRelationType(row: RelationTypeResp) {
  if (!row.relation_type_id) return
  try {
    await ElMessageBox.confirm('确定删除关系类型「' + row.relation_name + '」吗？', '删除关系类型', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch (e) {
    return
  }
  try {
    await deleteRelationType(Number(row.relation_type_id))
    ElMessage.success('关系类型已删除')
    await loadSchema()
  } catch (e) {
    /* 已提示 */
  }
}

/* ---------- 链路维护 ---------- */
const links = ref<LinkResp[]>([])
const linkLoading = ref(false)

async function loadLinks() {
  linkLoading.value = true
  try {
    const res = await listLinks()
    links.value = res.links || []
  } catch (e) {
    links.value = []
  } finally {
    linkLoading.value = false
  }
}

function codeName(code: string): string {
  const e = entityTypes.value.find((t) => t.type_code === code)
  return e ? e.type_name : code
}

const linkDialog = reactive({ visible: false, title: '新增链路', saving: false, mode: 'create' as 'create' | 'edit' })
const linkForm = reactive<{ link_code: string; link_name: string; link_order: string[]; description: string }>({
  link_code: '',
  link_name: '',
  link_order: [],
  description: '',
})

function openLinkDialog(mode: 'create' | 'edit', row?: LinkResp) {
  linkDialog.mode = mode
  linkDialog.title = mode === 'create' ? '新增链路' : '编辑链路'
  if (mode === 'create') {
    linkForm.link_code = ''
    linkForm.link_name = ''
    linkForm.link_order = []
    linkForm.description = ''
  } else if (row) {
    linkForm.link_code = row.link_code
    linkForm.link_name = row.link_name
    linkForm.link_order = [...(row.link_order || [])]
    linkForm.description = row.description || ''
  }
  linkDialog.visible = true
}

async function submitLinkDialog() {
  if (!linkForm.link_code.trim()) {
    ElMessage.warning('请输入链路编码')
    return
  }
  if (!linkForm.link_name.trim()) {
    ElMessage.warning('请输入链路名称')
    return
  }
  if (!linkForm.link_order.length) {
    ElMessage.warning('请选择至少一个链路概念')
    return
  }
  linkDialog.saving = true
  try {
    const payload = {
      link_code: linkForm.link_code.trim(),
      link_name: linkForm.link_name.trim(),
      link_order: [...linkForm.link_order],
      description: linkForm.description.trim() || null,
    }
    if (linkDialog.mode === 'create') {
      await createLink(payload)
      ElMessage.success('链路已新增')
    } else {
      await updateLink(linkForm.link_code.trim(), {
        link_name: linkForm.link_name.trim(),
        link_order: [...linkForm.link_order],
        description: linkForm.description.trim() || null,
      })
      ElMessage.success('链路已更新')
    }
    linkDialog.visible = false
    await loadLinks()
  } catch (e) {
    /* 已提示 */
  } finally {
    linkDialog.saving = false
  }
}

async function removeLink(row: LinkResp) {
  try {
    await ElMessageBox.confirm('确定删除链路「' + row.link_name + '」吗？删除后规则配置中将不再显示该链路。', '删除链路', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch (e) {
    return
  }
  try {
    await deleteLink(row.link_code)
    ElMessage.success('链路已删除')
    await loadLinks()
  } catch (e) {
    /* 已提示 */
  }
}

/* ---------- 映射规则 ---------- */
const mappings = ref<SchemaMappingItem[]>([])
const { page, pageSize, total, loading: mappingLoading, onPageChange, onSizeChange } = usePagination(10)

async function loadMappings() {
  mappingLoading.value = true
  try {
    const res = await listMappings(page.value, pageSize.value)
    mappings.value = res.items || []
    total.value = res.total
  } catch (e) {
    mappings.value = []
  } finally {
    mappingLoading.value = false
  }
}

function handlePageChange(p: number) {
  onPageChange(p)
  loadMappings()
}

function handleSizeChange(size: number) {
  onSizeChange(size)
  loadMappings()
}

function formatRule(rule: unknown): string {
  if (rule === null || rule === undefined) return '-'
  if (typeof rule === 'string') return rule || '-'
  try {
    return JSON.stringify(rule)
  } catch (e) {
    return String(rule)
  }
}

const mappingDialog = reactive({ visible: false, saving: false })
const mappingForm = reactive<{ source_table: string; source_field: string; target_concept: string; target_property: string; mapping_rule: string }>({
  source_table: '',
  source_field: '',
  target_concept: '',
  target_property: '',
  mapping_rule: '',
})

function openMappingDialog() {
  mappingForm.source_table = ''
  mappingForm.source_field = ''
  mappingForm.target_concept = ''
  mappingForm.target_property = ''
  mappingForm.mapping_rule = ''
  mappingDialog.visible = true
}

async function submitMappingDialog() {
  if (!mappingForm.source_table.trim() || !mappingForm.source_field.trim()) {
    ElMessage.warning('请填写源表和源字段')
    return
  }
  mappingDialog.saving = true
  try {
    await createMapping({
      source_table: mappingForm.source_table.trim(),
      source_field: mappingForm.source_field.trim(),
      target_concept: mappingForm.target_concept.trim() || null,
      target_property: mappingForm.target_property.trim() || null,
      mapping_rule: mappingForm.mapping_rule.trim() || null,
    })
    ElMessage.success('映射已新增')
    mappingDialog.visible = false
    await loadMappings()
  } catch (e) {
    /* 已提示 */
  } finally {
    mappingDialog.saving = false
  }
}

/* ---------- 执行迁移 ---------- */
const migrateDialog = reactive({ visible: false, saving: false, script: '' })
const migrateResult = ref<Record<string, unknown> | null>(null)

function openMigrateDialog() {
  migrateDialog.script = ''
  migrateResult.value = null
  migrateDialog.visible = true
}

async function submitMigrate() {
  if (!migrateDialog.script.trim()) {
    ElMessage.warning('请输入迁移脚本')
    return
  }
  migrateDialog.saving = true
  try {
    const res = await migrateSchema(migrateDialog.script.trim())
    migrateResult.value = res || {}
    ElMessage.success('迁移执行完成')
    await loadSchema()
  } catch (e) {
    /* 已提示 */
  } finally {
    migrateDialog.saving = false
  }
}

/* ---------- 同步 schema 配置到 Neo4j ---------- */
const syncingNeo4j = ref(false)

async function syncToNeo4j() {
  try {
    await ElMessageBox.confirm(
      '将把当前 schema 配置中的全部实体类型与关系类型同步写入 Neo4j（幂等）。是否继续？',
      '同步到 Neo4j',
      { type: 'info', confirmButtonText: '同步', cancelButtonText: '取消' },
    )
  } catch { return }
  syncingNeo4j.value = true
  try {
    const res = await syncSchemaToNeo4j()
    ElMessage.success(`已同步到 Neo4j：实体类型 ${res?.entity_types ?? 0} 个、关系类型 ${res?.relation_types ?? 0} 个`)
  } catch { /* 已提示 */ } finally {
    syncingNeo4j.value = false
  }
}

function formatResultValue(value: unknown): string {
  if (value === null || value === undefined) return '-'
  if (typeof value === 'object') {
    try {
      return JSON.stringify(value)
    } catch (e) {
      return String(value)
    }
  }
  return String(value)
}

onMounted(() => {
  loadAll()
})

onUnmounted(() => {
  destroySchemaGraph()
})
</script>

<style scoped>
.tab-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 12px;
}
.pagination-wrap {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.attr-table {
  width: 100%;
}
.op-disabled {
  display: inline-flex;
  gap: 8px;
}
.migrate-result {
  margin-top: 8px;
}
.result-row {
  font-size: 13px;
  line-height: 1.8;
  color: #606266;
  word-break: break-all;
}
.result-key {
  font-weight: 600;
  color: #303133;
  margin-right: 4px;
}
.preview-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}
.schema-graph-wrap {
  position: relative;
}
.schema-graph-wrap .legend {
  position: absolute;
  top: 10px;
  left: 10px;
  z-index: 10;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 8px 12px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}
.schema-graph-wrap .legend-title {
  font-size: 12px;
  color: #909399;
  margin-bottom: 4px;
}
.schema-graph-wrap .legend-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #606266;
  margin: 2px 0;
}
.schema-graph-wrap .legend-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  display: inline-block;
}
.schema-graph-wrap .legend-edge {
  width: 18px;
  height: 2px;
  background: #9ca6b5;
  display: inline-block;
}
.schema-graph-container {
  height: 560px;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  overflow: hidden;
  background: #fafbfc;
}
.link-order-tags {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
  line-height: 1.6;
}
.link-order-item {
  display: inline-block;
  background: #ecf5ff;
  color: #409eff;
  border-radius: 4px;
  padding: 1px 6px;
  font-size: 12px;
}
.link-order-arrow {
  color: #c0c4cc;
  font-size: 12px;
  margin: 0 2px;
}
.link-order-hint {
  margin-top: 6px;
  font-size: 12px;
  color: #909399;
}
</style>