<template>
  <div class="page-container">
    <PageHeader title="Schema 管理">
      <el-button :icon="Refresh" @click="loadAll">刷新</el-button>
      <el-button type="primary" :icon="Promotion" @click="openMigrateDialog">执行迁移</el-button>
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
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Delete, Refresh, Promotion } from '@element-plus/icons-vue'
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
} from '@/api/schema'
import type { EntityTypeResp, RelationTypeResp, SchemaMappingItem, AttributeDef } from '@/types/schema'

const NEO4J_TIP = 'Neo4j 实际标签，需先注册到数据库'

const activeTab = ref('entity')
const loading = ref(false)
const entityTypes = ref<EntityTypeResp[]>([])
const relationTypes = ref<RelationTypeResp[]>([])

const entityTypeNames = computed(() => entityTypes.value.map((t) => t.type_name).filter(Boolean))

async function loadAll() {
  await loadSchema()
  if (activeTab.value === 'mapping') loadMappings()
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
</style>