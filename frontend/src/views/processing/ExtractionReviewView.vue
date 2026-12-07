<template>
  <div class="page-container">
    <PageHeader title="抽取审核" />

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
        <el-button :icon="Refresh" :loading="reExtracting" @click="reExtract">重新抽取</el-button>
        <el-button :icon="Link" :loading="linking" @click="openLinkDialog">关联实体</el-button>
        <el-button type="success" :loading="approving" @click="approve(1)">审核通过</el-button>
        <el-button type="danger" :loading="approving" @click="approve(0)">审核驳回</el-button>
      </div>
    </div>

    <div class="page-card">
      <el-tabs v-model="activeTab">
        <!-- 摘要 -->
        <el-tab-pane name="summary" label="摘要">
          <div v-if="!docId" class="tab-empty">
            <EmptyState description="请先选择文件" :image-size="60" />
          </div>
          <div v-else-if="summaryLoading" v-loading="true" style="min-height: 200px" />
          <template v-else>
            <div class="summary-grid">
              <div class="summary-card">
                <div class="summary-title">基本信息</div>
                <pre class="summary-content">{{ summary.basic || '暂无' }}</pre>
              </div>
              <div class="summary-card">
                <div class="summary-title">实体信息</div>
                <pre class="summary-content">{{ summary.entity || '暂无' }}</pre>
              </div>
              <div class="summary-card summary-abstract">
                <div class="summary-title">摘要</div>
                <div class="abstract-scroll">{{ summary.abstract || '暂无' }}</div>
              </div>
            </div>
            <div class="summary-footer">
              <el-button :icon="Download" @click="openPendingExportDialog">待审核导出</el-button>
            </div>
          </template>
        </el-tab-pane>

        <!-- 实体 -->
        <el-tab-pane name="entity" label="实体">
          <div class="flex-between mb-16">
            <span class="text-secondary">共 {{ entityPager.total }} 条</span>
            <el-button type="primary" :icon="Plus" :disabled="!docId" @click="openEntityDialog('create')">新增实体</el-button>
          </div>
          <EmptyState v-if="!docId" description="请先选择文件" :image-size="60" />
          <template v-else>
            <el-table v-loading="entityLoading" :data="entities" stripe>
              <el-table-column prop="entity_name" label="实体名称" min-width="140" show-overflow-tooltip />
              <el-table-column prop="tag" label="标签" width="100">
                <template #default="{ row }">
                  <el-tag v-if="row.tag" size="small">{{ row.tag }}</el-tag>
                  <span v-else class="text-secondary">-</span>
                </template>
              </el-table-column>
              <el-table-column label="同义词" min-width="160">
                <template #default="{ row }">
                  <span :title="(row.synonyms || []).join('、')">{{ (row.synonyms || []).join('、') || '-' }}</span>
                </template>
              </el-table-column>
              <el-table-column label="原文片段" min-width="200" show-overflow-tooltip>
                <template #default="{ row }">{{ truncate(row.fragment, 60) || '-' }}</template>
              </el-table-column>
              <el-table-column label="操作" width="140" fixed="right">
                <template #default="{ row }">
                  <el-button link type="primary" size="small" @click="openEntityDialog('edit', row)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="removeEntity(row)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
            <div v-if="entities.length" class="pager">
              <el-pagination
                :current-page="entityPager.currentPage"
                :page-size="entityPager.pageSize"
                :total="entityPager.total"
                :page-sizes="[10, 20, 50]"
                layout="total, sizes, prev, pager, next"
                @current-change="onEntityPageChange"
                @size-change="onEntitySizeChange"
              />
            </div>
            <EmptyState v-else-if="!entityLoading" description="暂无实体" :image-size="60" />
          </template>
        </el-tab-pane>

        <!-- 关系 -->
        <el-tab-pane name="relation" label="关系">
          <div class="flex-between mb-16">
            <span class="text-secondary">共 {{ relationPager.total }} 条</span>
          </div>
          <EmptyState v-if="!docId" description="请先选择文件" :image-size="60" />
          <template v-else>
            <el-table v-loading="relationLoading" :data="relations" stripe>
              <el-table-column prop="from" label="起始实体" min-width="160" show-overflow-tooltip />
              <el-table-column prop="relation" label="关系" min-width="160" show-overflow-tooltip />
              <el-table-column prop="to" label="目标实体" min-width="160" show-overflow-tooltip />
              <el-table-column label="操作" width="140" fixed="right">
                <template #default="{ row }">
                  <el-button link type="primary" size="small" @click="openRelationDialog(row)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="removeRelation(row)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
            <div v-if="relations.length" class="pager">
              <el-pagination
                :current-page="relationPager.currentPage"
                :page-size="relationPager.pageSize"
                :total="relationPager.total"
                :page-sizes="[10, 20, 50]"
                layout="total, sizes, prev, pager, next"
                @current-change="onRelationPageChange"
                @size-change="onRelationSizeChange"
              />
            </div>
            <EmptyState v-else-if="!relationLoading" description="暂无关系" :image-size="60" />
          </template>
        </el-tab-pane>

        <!-- 冲突 -->
        <el-tab-pane name="conflict" label="冲突">
          <EmptyState v-if="!docId" description="请先选择文件" :image-size="60" />
          <div v-else-if="conflictLoading" v-loading="true" style="min-height: 200px" />
          <template v-else>
            <div v-for="c in conflicts" :key="c.exist + c.new" class="conflict-item">
              <div class="conflict-text">
                <span class="conflict-exist">{{ c.exist }}</span>
                <span class="conflict-arrow">→</span>
                <span class="conflict-new">{{ c.new }}</span>
              </div>
              <el-button type="primary" plain size="small" @click="judgeConflict(c)">判定</el-button>
            </div>
            <EmptyState v-if="!conflicts.length && !conflictLoading" description="暂无冲突" :image-size="60" />
          </template>
        </el-tab-pane>
      </el-tabs>
    </div>

    <!-- 驳回原因弹窗 -->
    <el-dialog v-model="rejectVisible" title="审核驳回" width="480px">
      <el-input v-model="rejectReason" type="textarea" :rows="4" placeholder="请输入驳回原因" />
      <template #footer>
        <el-button @click="rejectVisible = false">取消</el-button>
        <el-button type="danger" :loading="approving" @click="doApprove(0, rejectReason)">确认驳回</el-button>
      </template>
    </el-dialog>

    <!-- 实体新增/编辑弹窗 -->
    <el-dialog v-model="entityDialogVisible" :title="entityDialogMode === 'create' ? '新增实体' : '编辑实体'" width="560px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item v-if="entityDialogMode === 'create'" label="概念">
          <el-select v-model="entityForm.concept" filterable clearable placeholder="选择或输入概念" style="width: 100%">
            <el-option v-for="c in concepts" :key="c.concept_id" :value="c.concept_name" :label="c.concept_name" />
          </el-select>
        </el-form-item>
        <el-form-item label="实体名称">
          <el-input v-model="entityForm.entity_name" placeholder="实体名称" />
        </el-form-item>
        <el-form-item label="标签">
          <el-input v-model="entityForm.tag" placeholder="如：设备 / 部件 / 故障" />
        </el-form-item>
        <el-form-item label="原文片段">
          <el-input v-model="entityForm.fragment" type="textarea" :rows="3" placeholder="实体出处原文片段" />
        </el-form-item>
        <el-form-item label="同义词">
          <el-select v-model="entityForm.synonyms" multiple filterable allow-create placeholder="输入同义词后回车添加" style="width: 100%" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="entityForm.desc" type="textarea" :rows="3" placeholder="实体描述（可选）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="entityDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="entitySaving" @click="saveEntity">保存</el-button>
      </template>
    </el-dialog>

    <!-- 关系编辑弹窗 -->
    <el-dialog v-model="relationDialogVisible" title="编辑关系" width="480px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="起始实体">
          <el-input v-model="relationForm.from" placeholder="起始实体名称" />
        </el-form-item>
        <el-form-item label="关系">
          <el-input v-model="relationForm.relation" placeholder="关系类型" />
        </el-form-item>
        <el-form-item label="目标实体">
          <el-input v-model="relationForm.to" placeholder="目标实体名称" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="relationDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="relationSaving" @click="saveRelation">保存</el-button>
      </template>
    </el-dialog>

    <!-- 冲突判定结果弹窗 -->
    <el-dialog v-model="judgeVisible" title="冲突判定" width="480px">
      <div v-if="judgeResult" class="judge-result">
        <div class="judge-row">
          <span class="judge-label">是否冲突：</span>
          <el-tag :type="judgeResult.conflict ? 'danger' : 'success'" size="small">
            {{ judgeResult.conflict ? '存在冲突' : '无冲突' }}
          </el-tag>
        </div>
        <div class="judge-row"><span class="judge-label">相似度：</span>{{ judgeResult.similarity ?? '-' }}</div>
        <div class="judge-row"><span class="judge-label">匹配实体：</span>{{ judgeResult.matched || '-' }}</div>
        <div class="judge-row"><span class="judge-label">说明：</span>{{ judgeResult.message || '-' }}</div>
      </div>
    </el-dialog>

    <!-- 待审核导出弹窗 -->
    <el-dialog v-model="pendingExportVisible" title="待审核导出" width="420px">
      <div v-if="pendingExport" class="export-counts">
        <div class="export-count-row"><span>实体</span><b>{{ pendingExport.entity_count }}</b></div>
        <div class="export-count-row"><span>关系</span><b>{{ pendingExport.relation_count }}</b></div>
        <div class="export-count-row"><span>属性</span><b>{{ pendingExport.attribute_count }}</b></div>
        <el-divider />
        <div class="export-count-row export-total"><span>合计</span><b>{{ pendingExport.total }}</b></div>
      </div>
      <template #footer>
        <el-button @click="pendingExportVisible = false">关闭</el-button>
        <el-button type="primary" @click="goExportPage">跳转导出页</el-button>
      </template>
    </el-dialog>

    <!-- 关联实体弹窗 -->
    <el-dialog v-model="linkVisible" title="关联实体" width="420px">
      <el-select v-model="linkEntityIds" multiple filterable placeholder="勾选要关联的实体" style="width: 100%">
        <el-option v-for="e in linkEntityOptions" :key="e.entity_id" :value="e.entity_id" :label="e.entity_name" />
      </el-select>
      <template #footer>
        <el-button @click="linkVisible = false">取消</el-button>
        <el-button type="primary" :loading="linking" :disabled="!linkEntityIds.length" @click="doLinkEntities">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Link, Download, Plus } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { listFiles, getFile } from '@/api/file'
import {
  getExtractionSummary,
  getExtractionConcepts,
  listEntities,
  createEntity,
  updateEntity,
  deleteEntity,
  listRelations,
  updateRelation,
  deleteRelation,
  getConflicts,
  judgmentConflict,
  approveExtraction,
  reExtraction,
  getPendingExportCount,
  linkEntities,
} from '@/api/extraction'
import { usePagination } from '@/composables/usePagination'
import { truncate } from '@/utils/format'
import type {
  SummaryResp,
  EntityItem,
  RelationItem,
  ConflictItem,
  ConceptResp,
  PendingExportCountResp,
} from '@/types/extraction'
import type { FileListResp } from '@/types/file'
const route = useRoute()
const router = useRouter()

const files = ref<FileListResp[]>([])
const fileLoading = ref(false)
const docId = ref('')
const activeTab = ref('summary')

/* ---- 摘要 ---- */
const summary = ref<SummaryResp>({ basic: '', entity: '', abstract: '' })
const summaryLoading = ref(false)
/* ---- 实体 ---- */
const entities = ref<EntityItem[]>([])
const entityLoading = ref(false)
const concepts = ref<ConceptResp[]>([])
const entityPagination = usePagination(20)
const entityPager = computed(() => entityPagination.pagination.value)
const entityDialogVisible = ref(false)
const entityDialogMode = ref<'create' | 'edit'>('create')
const entitySaving = ref(false)
const editingEntity = ref<EntityItem | null>(null)
const entityForm = reactive({
  concept: '',
  entity_name: '',
  tag: '',
  fragment: '',
  synonyms: [] as string[],
  desc: '',
})
/* ---- 关系 ---- */
const relations = ref<RelationItem[]>([])
const relationLoading = ref(false)
const relationPagination = usePagination(20)
const relationPager = computed(() => relationPagination.pagination.value)
const relationDialogVisible = ref(false)
const relationSaving = ref(false)
const editingRelation = ref<RelationItem | null>(null)
const relationForm = reactive({ from: '', relation: '', to: '' })
/* ---- 冲突 ---- */
const conflicts = ref<ConflictItem[]>([])
const conflictLoading = ref(false)
const judgeVisible = ref(false)
const judgeResult = ref<{ conflict: boolean; matched: string | null; similarity: number | null; message: string } | null>(null)
/* ---- 导出 / 关联 ---- */
const pendingExportVisible = ref(false)
const pendingExport = ref<PendingExportCountResp | null>(null)
const linkVisible = ref(false)
const linking = ref(false)
const linkEntityIds = ref<string[]>([])
const linkEntityOptions = ref<EntityItem[]>([])
/* ---- 审核 ---- */
const reExtracting = ref(false)
const approving = ref(false)
const rejectVisible = ref(false)
const rejectReason = ref('')
async function loadFiles() {
  fileLoading.value = true
  try {
    const res = await listFiles({ page: 1, page_size: 100 })
    files.value = res.items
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
  entities.value = []
  relations.value = []
  conflicts.value = []
  summary.value = { basic: '', entity: '', abstract: '' }
  entityPagination.reset()
  relationPagination.reset()
  if (docId.value) {
    loadSummary()
    loadEntities()
    loadRelations()
    loadConflicts()
    loadConcepts()
  }
})
/* ---- 摘要 ---- */
async function loadSummary() {
  if (!docId.value) return
  summaryLoading.value = true
  try {
    summary.value = await getExtractionSummary(docId.value)
  } finally {
    summaryLoading.value = false
  }
}
/* ---- 实体 ---- */
async function loadConcepts() {
  if (!docId.value) return
  try {
    concepts.value = await getExtractionConcepts(docId.value)
  } catch { /* 概念列表加载失败不阻塞 */ }
}

async function loadEntities() {
  if (!docId.value) return
  entityLoading.value = true
  try {
    const res = await listEntities(docId.value, entityPagination.page.value, entityPagination.pageSize.value)
    entities.value = res.items
    entityPagination.total.value = res.total
  } finally {
    entityLoading.value = false
  }
}

function onEntityPageChange(p: number) {
  entityPagination.onPageChange(p)
  loadEntities()
}

function onEntitySizeChange(size: number) {
  entityPagination.onSizeChange(size)
  loadEntities()
}
function openEntityDialog(mode: 'create' | 'edit', row?: EntityItem) {
  if (!docId.value) return
  entityDialogMode.value = mode
  editingEntity.value = row ?? null
  entityForm.concept = ''
  entityForm.entity_name = row?.entity_name ?? ''
  entityForm.tag = row?.tag ?? ''
  entityForm.fragment = row?.fragment ?? ''
  entityForm.synonyms = row?.synonyms ? [...row.synonyms] : []
  entityForm.desc = row?.desc ?? ''
  entityDialogVisible.value = true
}
async function saveEntity() {
  if (!docId.value) return
  if (!entityForm.entity_name.trim()) {
    ElMessage.warning('请填写实体名称')
    return
  }
  entitySaving.value = true
  try {
    if (entityDialogMode.value === 'create') {
      await createEntity(docId.value, {
        concept: entityForm.concept,
        entity_name: entityForm.entity_name,
        fragment: entityForm.fragment,
        synonyms: entityForm.synonyms,
        desc: entityForm.desc || null,
        tag: entityForm.tag,
      })
      ElMessage.success('实体已新增')
    } else if (editingEntity.value) {
      await updateEntity(docId.value, editingEntity.value.entity_id, {
        entity_name: entityForm.entity_name,
        tag: entityForm.tag,
        desc: entityForm.desc || null,
        synonyms: entityForm.synonyms,
        fragment: entityForm.fragment,
      })
      ElMessage.success('实体已更新')
    }
    entityDialogVisible.value = false
    await loadEntities()
  } finally {
    entitySaving.value = false
  }
}
async function removeEntity(row: EntityItem) {
  if (!docId.value) return
  try {
    await ElMessageBox.confirm(`确定删除实体「${row.entity_name}」吗？`, '删除实体', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteEntity(docId.value, row.entity_id)
    ElMessage.success('实体已删除')
    await loadEntities()
  } catch { /* 已全局提示 */ }
}
/* ---- 关系 ---- */
async function loadRelations() {
  if (!docId.value) return
  relationLoading.value = true
  try {
    const res = await listRelations(docId.value, relationPagination.page.value, relationPagination.pageSize.value)
    relations.value = res.items
    relationPagination.total.value = res.total
  } finally {
    relationLoading.value = false
  }
}

function onRelationPageChange(p: number) {
  relationPagination.onPageChange(p)
  loadRelations()
}

function onRelationSizeChange(size: number) {
  relationPagination.onSizeChange(size)
  loadRelations()
}

function openRelationDialog(row: RelationItem) {
  if (!docId.value) return
  editingRelation.value = row
  relationForm.from = row.from
  relationForm.relation = row.relation
  relationForm.to = row.to
  relationDialogVisible.value = true
}

async function saveRelation() {
  if (!docId.value || !editingRelation.value) return
  relationSaving.value = true
  try {
    await updateRelation(docId.value, editingRelation.value.relation_id, {
      from: relationForm.from,
      relation: relationForm.relation,
      to: relationForm.to,
    })
    ElMessage.success('关系已更新')
    relationDialogVisible.value = false
    await loadRelations()
  } finally {
    relationSaving.value = false
  }
}

async function removeRelation(row: RelationItem) {
  if (!docId.value) return
  try {
    await ElMessageBox.confirm(`确定删除该关系「${row.from} → ${row.to}」吗？`, '删除关系', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteRelation(docId.value, row.relation_id)
    ElMessage.success('关系已删除')
    await loadRelations()
  } catch { /* 已全局提示 */ }
}
/* ---- 冲突 ---- */
async function loadConflicts() {
  if (!docId.value) return
  conflictLoading.value = true
  try {
    conflicts.value = await getConflicts(docId.value)
  } finally {
    conflictLoading.value = false
  }
}

async function judgeConflict(item: ConflictItem) {
  if (!docId.value) return
  judgeResult.value = null
  judgeVisible.value = true
  try {
    const res = await judgmentConflict(docId.value, item.new)
    judgeResult.value = {
      conflict: Boolean(res.conflict),
      matched: (res.matched as string | null) ?? null,
      similarity: (res.similarity as number | null) ?? null,
      message: (res.message as string) || '',
    }
  } catch {
    judgeVisible.value = false
  }
}
/* ---- 审核 ---- */
function approve(audit: 0 | 1) {
  if (!docId.value) return
  if (audit === 1) {
    ElMessageBox.confirm('确定审核通过当前文件的抽取结果吗？', '审核通过', {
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
    await approveExtraction(docId.value, { audit, reason })
    ElMessage.success(audit === 1 ? '审核已通过' : '已驳回')
    rejectVisible.value = false
    rejectReason.value = ''
  } finally {
    approving.value = false
  }
}

async function reExtract() {
  if (!docId.value) return
  try {
    await ElMessageBox.confirm('重新抽取将覆盖当前抽取结果，确定继续？', '重新抽取', {
      type: 'warning',
      confirmButtonText: '重新抽取',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  reExtracting.value = true
  try {
    await reExtraction(docId.value)
    ElMessage.success('重新抽取完成')
    loadSummary()
    loadEntities()
    loadRelations()
    loadConflicts()
  } finally {
    reExtracting.value = false
  }
}
/* ---- 待审核导出 ---- */
async function openPendingExportDialog() {
  if (!docId.value) return
  pendingExport.value = null
  pendingExportVisible.value = true
  try {
    pendingExport.value = await getPendingExportCount(docId.value)
  } catch {
    pendingExportVisible.value = false
  }
}

function goExportPage() {
  pendingExportVisible.value = false
  router.push('/export')
}
/* ---- 关联实体 ---- */
async function openLinkDialog() {
  if (!docId.value) return
  linkEntityIds.value = []
  linkVisible.value = true
  try {
    const res = await listEntities(docId.value, 1, 200)
    linkEntityOptions.value = res.items
  } catch {
    linkVisible.value = false
  }
}

async function doLinkEntities() {
  if (!docId.value || !linkEntityIds.value.length) return
  linking.value = true
  try {
    await linkEntities(docId.value, linkEntityIds.value)
    ElMessage.success('关联成功')
    linkVisible.value = false
  } finally {
    linking.value = false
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
.tab-empty {
  padding: 24px 0;
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}
.summary-card {
  border: 1px solid #e4e7ed;
  border-radius: 8px;
  padding: 14px;
  display: flex;
  flex-direction: column;
}
.summary-title {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 8px;
}
.summary-content {
  margin: 0;
  font-size: 13px;
  color: #606266;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.7;
}
.summary-abstract {
  max-height: 320px;
}
.abstract-scroll {
  overflow-y: auto;
  max-height: 260px;
  font-size: 13px;
  color: #606266;
  line-height: 1.7;
  word-break: break-word;
}
.summary-footer {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.conflict-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  margin-bottom: 10px;
}
.conflict-text {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.conflict-exist {
  color: #909399;
  text-decoration: line-through;
}
.conflict-new {
  color: #f56c6c;
  font-weight: 600;
}
.conflict-arrow {
  color: #c0c4cc;
}
.judge-result {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.judge-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  color: #606266;
}
.judge-label {
  color: #909399;
  flex-shrink: 0;
}
.export-counts {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.export-count-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  color: #606266;
}
.export-count-row b {
  font-size: 18px;
  color: #409eff;
}
.export-total b {
  color: #e6a23c;
}
</style>
