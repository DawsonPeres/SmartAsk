<template>
  <div class="page-container">
    <PageHeader title="规则配置">
      <el-button :icon="Upload" @click="openImportDialog">xlsx 规则导入</el-button>
    </PageHeader>

    <div class="rule-layout">
      <!-- 左侧：模板列表 -->
      <div class="rule-left">
        <div class="left-header">
          <h3 class="section-title">模板列表</h3>
          <el-button type="primary" size="small" :icon="Plus" @click="openCreateTemplate">新建模板</el-button>
        </div>
        <div class="template-list" v-loading="templatesLoading">
          <el-empty v-if="!templatesLoading && templates.length === 0" description="暂无模板" :image-size="60" />
          <div
            v-for="t in templates"
            :key="t.template_code"
            class="template-item"
            :class="{ active: t.template_code === selectedCode }"
            @click="selectTemplate(t)"
          >
            <div class="tpl-main">
              <span class="tpl-name">{{ t.template_name }}</span>
              <el-tag :type="t.status === 1 ? 'success' : 'info'" size="small">{{ t.status === 1 ? '启用' : '停用' }}</el-tag>
            </div>
            <div class="tpl-code">{{ t.template_code }} · v{{ t.version }}</div>
            <div class="tpl-actions">
              <el-button link type="primary" size="small" @click.stop="openEditTemplate(t)">编辑</el-button>
              <el-button link type="danger" size="small" @click.stop="onDeleteTemplate(t)">删除</el-button>
            </div>
          </div>
        </div>
        <div class="left-pagination">
          <el-pagination
            layout="prev, pager, next"
            :total="total"
            :page-size="pageSize"
            :current-page="page"
            @current-change="onPageChange"
          />
        </div>
      </div>

      <!-- 右侧：规则明细 -->
      <div class="rule-right">
        <template v-if="detail">
          <div class="detail-header">
            <div class="detail-info">
              <h3 class="detail-title">{{ detail.template.template_name }}</h3>
              <div class="detail-meta">
                <el-tag :type="detail.template.status === 1 ? 'success' : 'info'" size="small">{{ detail.template.status === 1 ? '启用' : '停用' }}</el-tag>
                <span class="text-secondary">编码：{{ detail.template.template_code }}</span>
                <span class="text-secondary">版本：v{{ detail.template.version }}</span>
                <span class="text-secondary" v-if="detail.template.update_at">更新：{{ formatDateTime(detail.template.update_at) }}</span>
              </div>
              <div class="detail-desc" v-if="detail.template.description">{{ detail.template.description }}</div>
            </div>
            <el-button type="primary" size="small" :icon="Plus" @click="openCreateItem">新增规则项</el-button>
          </div>
          <el-table :data="detail.items" v-loading="itemsLoading" border class="items-table">
            <el-table-column label="链路" min-width="100" show-overflow-tooltip>
              <template #default="{ row }">
                <el-tag v-if="row.link_name" size="small" type="info">{{ row.link_name }}</el-tag>
                <span v-else class="text-secondary">-</span>
              </template>
            </el-table-column>
            <el-table-column prop="entity_type" label="实体类型" min-width="110" show-overflow-tooltip />
            <el-table-column prop="attr_name" label="属性名" min-width="100" show-overflow-tooltip />
            <el-table-column prop="rule_text" label="规则文本" min-width="160" show-overflow-tooltip />
            <el-table-column prop="new_rule_text" label="新规则文本" min-width="160" show-overflow-tooltip />
            <el-table-column prop="supplement_rule" label="补充规则" min-width="140" show-overflow-tooltip />
            <el-table-column prop="process_mode" label="处理方式" min-width="90" show-overflow-tooltip />
            <el-table-column label="示例文本" min-width="140">
              <template #default="{ row }">
                <el-tooltip :content="row.sample_text || '-'" placement="top" :disabled="!row.sample_text">
                  <span class="sample-text">{{ truncate(row.sample_text, 30) || '-' }}</span>
                </el-tooltip>
              </template>
            </el-table-column>
            <el-table-column prop="sort_order" label="排序" width="70" align="center" />
            <el-table-column label="状态" width="80" align="center">
              <template #default="{ row }">
                <el-tag :type="row.status === 1 ? 'success' : 'info'" size="small">{{ row.status === 1 ? '启用' : '停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="160" align="center" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openEditItem(row)">编辑</el-button>
                <el-button link :type="row.status === 1 ? 'warning' : 'success'" size="small" @click="toggleItemStatus(row)">{{ row.status === 1 ? '停用' : '启用' }}</el-button>
                <el-button link type="danger" size="small" @click="onDeleteItem(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </template>
        <EmptyState v-else description="请选择左侧模板" />
      </div>
    </div>

    <!-- 新建/编辑模板弹窗 -->
    <el-dialog
      v-model="templateDialogVisible"
      :title="templateFormMode === 'create' ? '新建模板' : '编辑模板'"
      width="520px"
    >
      <el-form ref="templateFormRef" :model="templateForm" :rules="templateRules" label-width="90px">
        <el-form-item label="模板编码" prop="template_code">
          <el-input v-model="templateForm.template_code" placeholder="请输入模板编码" :disabled="templateFormMode === 'edit'" />
        </el-form-item>
        <el-form-item label="模板名称" prop="template_name">
          <el-input v-model="templateForm.template_name" placeholder="请输入模板名称" />
        </el-form-item>
        <el-form-item label="描述" prop="description">
          <el-input v-model="templateForm.description" type="textarea" :rows="3" placeholder="请输入模板描述（可选）" />
        </el-form-item>
        <el-form-item v-if="templateFormMode === 'edit'" label="状态" prop="status">
          <el-switch v-model="templateForm.status" :active-value="1" :inactive-value="0" active-text="启用" inactive-text="停用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="templateDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="templateSaving" @click="submitTemplateForm">保存</el-button>
      </template>
    </el-dialog>

    <!-- 新增/编辑规则项弹窗 -->
    <el-dialog
      v-model="itemDialogVisible"
      :title="itemFormMode === 'create' ? '新增规则项' : '编辑规则项'"
      width="640px"
    >
      <el-form ref="itemFormRef" :model="itemForm" :rules="itemRules" label-width="90px">
        <el-form-item label="Schema链路" prop="link_code">
          <el-select
            v-model="itemForm.link_code"
            placeholder="请选择 Schema 链路（可选）"
            clearable
            :loading="linksLoading"
            @change="onLinkChange"
          >
            <el-option v-for="l in links" :key="l.link_code" :value="l.link_code" :label="l.link_name" />
          </el-select>
        </el-form-item>
        <el-form-item label="概念" prop="entity_type">
          <el-select
            v-model="itemForm.entity_type"
            placeholder="请选择链路中的概念（必填）"
            filterable
            :disabled="!linkConcepts.length"
            @change="onConceptChange"
          >
            <el-option v-for="c in linkConcepts" :key="c.type_code" :value="c.type_name" :label="c.type_name" />
          </el-select>
        </el-form-item>
        <el-form-item label="属性名" prop="attr_name">
          <el-select
            v-model="itemForm.attr_name"
            placeholder="请选择该概念的属性（可选，留空表示概念本身）"
            clearable
            filterable
            :disabled="!selectedConceptAttrs.length"
          >
            <el-option v-for="a in selectedConceptAttrs" :key="a" :value="a" :label="a" />
          </el-select>
        </el-form-item>
        <el-form-item label="规则文本" prop="rule_text">
          <el-input v-model="itemForm.rule_text" type="textarea" :rows="2" placeholder="请输入抽取提示词规则，如：从『问题描述』中抽取故障现象" />
        </el-form-item>
        <el-form-item label="新规则文本" prop="new_rule_text">
          <el-input v-model="itemForm.new_rule_text" type="textarea" :rows="2" placeholder="请输入新的抽取规则（可选）" />
        </el-form-item>
        <el-form-item label="补充规则" prop="supplement_rule">
          <el-input v-model="itemForm.supplement_rule" type="textarea" :rows="2" placeholder="请输入补充抽取规则（可选）" />
        </el-form-item>
        <el-form-item label="处理方式" prop="process_mode">
          <el-select v-model="itemForm.process_mode" placeholder="请选择处理方式（可选）" clearable>
            <el-option value="抽取原文" label="抽取原文" />
            <el-option value="抽取原文片段" label="抽取原文片段" />
            <el-option value="模型总结" label="模型总结" />
            <el-option value="表达式规则" label="表达式规则" />
          </el-select>
        </el-form-item>
        <el-form-item label="示例文本" prop="sample_text">
          <el-input v-model="itemForm.sample_text" type="textarea" :rows="3" placeholder="请输入示例文本（可选，用于 few-shot 对齐）" />
        </el-form-item>
        <el-form-item label="排序" prop="sort_order">
          <el-input-number v-model="itemForm.sort_order" :min="0" :max="9999" />
        </el-form-item>
        <el-form-item v-if="itemFormMode === 'edit'" label="状态" prop="status">
          <el-switch v-model="itemForm.status" :active-value="1" :inactive-value="0" active-text="启用" inactive-text="停用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="itemDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="itemSaving" @click="submitItemForm">保存</el-button>
      </template>
    </el-dialog>

    <!-- xlsx 规则导入弹窗 -->
    <el-dialog v-model="importDialogVisible" title="xlsx 规则导入" width="520px">
      <el-form label-width="90px">
        <el-form-item label="文件路径">
          <el-input v-model="importForm.xlsxPath" placeholder="请输入服务器端 xlsx 文件路径" />
        </el-form-item>
        <el-form-item label="覆盖模式">
          <el-switch v-model="importForm.overwrite" active-text="覆盖" inactive-text="跳过" />
        </el-form-item>
        <el-form-item label="">
          <div class="hint">请输入服务器端 xlsx 文件路径（含 案例规则 / 安监报规则 两个 sheet）。</div>
        </el-form-item>
      </el-form>
      <el-alert v-if="importResult" type="success" :closable="false" class="import-result">
        <div>模板编码：{{ importResult.template_code }}</div>
        <div>导入条数：{{ importResult.imported_count }} · 跳过条数：{{ importResult.skipped_count }}</div>
      </el-alert>
      <template #footer>
        <el-button @click="importDialogVisible = false">关闭</el-button>
        <el-button type="primary" :loading="importing" @click="submitImport">开始导入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { Plus, Upload } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { truncate, formatDateTime } from '@/utils/format'
import {
  listTemplates,
  createTemplate,
  updateTemplate,
  deleteTemplate,
  getTemplateDetail,
  addRuleItem,
  updateRuleItem,
  deleteRuleItem,
  importRuleXlsx,
} from '@/api/rule'
import { listLinks, getLinkDetail } from '@/api/schema'
import type { RuleTemplateResp, RuleItemResp, RuleTemplateDetail, RuleImportResp } from '@/types/rule'
import type { LinkResp, LinkConcept } from '@/types/schema'

// ========== Schema 链路（规则项选择） ==========
const links = ref<LinkResp[]>([])
const linksLoading = ref(false)
const linkConcepts = ref<LinkConcept[]>([])
const selectedConceptAttrs = ref<string[]>([])

async function loadLinks() {
  linksLoading.value = true
  try {
    const data = await listLinks()
    links.value = data.links || []
  } catch {
    /* 已提示 */
  } finally {
    linksLoading.value = false
  }
}

async function onLinkChange(linkCode?: string) {
  linkConcepts.value = []
  selectedConceptAttrs.value = []
  itemForm.entity_type = ''
  itemForm.attr_name = ''
  if (!linkCode) return
  try {
    const data = await getLinkDetail(linkCode)
    linkConcepts.value = data.concepts || []
    itemForm.link_name = data.link?.link_name ?? ''
  } catch {
    /* 已提示 */
  }
}

function onConceptChange(typeName?: string) {
  selectedConceptAttrs.value = []
  itemForm.attr_name = ''
  if (!typeName) return
  const concept = linkConcepts.value.find(c => c.type_name === typeName)
  if (concept) {
    selectedConceptAttrs.value = (concept.attributes || []).map(a => a.attribute_name)
  }
}

// ========== 模板列表（左侧） ==========
const templates = ref<RuleTemplateResp[]>([])
const page = ref(1)
const pageSize = 10
const total = ref(0)
const templatesLoading = ref(false)
const selectedCode = ref('')
const detail = ref<RuleTemplateDetail | null>(null)
const itemsLoading = ref(false)

async function loadTemplates() {
  templatesLoading.value = true
  try {
    const data = await listTemplates(page.value, pageSize)
    templates.value = data.items
    total.value = data.total
  } catch {
    /* 错误已由 http 层统一提示 */
  } finally {
    templatesLoading.value = false
  }
}

function onPageChange(p: number) {
  page.value = p
  loadTemplates()
}

async function loadDetail(code: string) {
  itemsLoading.value = true
  try {
    const data = await getTemplateDetail(code)
    detail.value = data
  } catch {
    /* 已提示 */
  } finally {
    itemsLoading.value = false
  }
}

async function selectTemplate(t: RuleTemplateResp) {
  selectedCode.value = t.template_code
  detail.value = null
  loadDetail(t.template_code)
}

// ========== 新建/编辑模板 ==========
type TemplateFormMode = 'create' | 'edit'
const templateDialogVisible = ref(false)
const templateFormMode = ref<TemplateFormMode>('create')
const templateSaving = ref(false)
const templateFormRef = ref<FormInstance>()
const templateForm = reactive({
  template_code: '',
  template_name: '',
  description: '',
  status: 1 as number,
})
const templateRules: FormRules = {
  template_code: [{ required: true, message: '请输入模板编码', trigger: 'blur' }],
  template_name: [{ required: true, message: '请输入模板名称', trigger: 'blur' }],
}

function resetTemplateForm(mode: TemplateFormMode, t?: RuleTemplateResp) {
  templateFormMode.value = mode
  templateForm.template_code = t?.template_code ?? ''
  templateForm.template_name = t?.template_name ?? ''
  templateForm.description = t?.description ?? ''
  templateForm.status = t?.status ?? 1
}

function openCreateTemplate() {
  resetTemplateForm('create')
  templateFormRef.value?.clearValidate?.()
  templateDialogVisible.value = true
}

function openEditTemplate(t: RuleTemplateResp) {
  resetTemplateForm('edit', t)
  templateFormRef.value?.clearValidate?.()
  templateDialogVisible.value = true
}

async function submitTemplateForm() {
  const valid = await templateFormRef.value?.validate().catch(() => false)
  if (!valid) return
  templateSaving.value = true
  try {
    if (templateFormMode.value === 'create') {
      await createTemplate({
        template_code: templateForm.template_code,
        template_name: templateForm.template_name,
        description: templateForm.description || null,
      })
      ElMessage.success('模板创建成功')
      // 新建后回到第一页刷新，便于看到新模板
      page.value = 1
      await loadTemplates()
    } else {
      await updateTemplate(templateForm.template_code, {
        template_name: templateForm.template_name,
        description: templateForm.description || null,
        status: templateForm.status,
      })
      ElMessage.success('模板更新成功')
      await loadTemplates()
      // 同步刷新右侧明细（模板信息可能变化）
      if (selectedCode.value === templateForm.template_code) {
        loadDetail(selectedCode.value)
      }
    }
    templateDialogVisible.value = false
  } catch {
    /* 已提示 */
  } finally {
    templateSaving.value = false
  }
}

async function onDeleteTemplate(t: RuleTemplateResp) {
  const msg = '删除模板「' + t.template_name + '」将同时级联删除其下全部规则项，且不可恢复，确认删除？'
  try {
    await ElMessageBox.confirm(msg, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return // 用户取消
  }
  try {
    await deleteTemplate(t.template_code)
    ElMessage.success('模板删除成功')
    if (selectedCode.value === t.template_code) {
      selectedCode.value = ''
      detail.value = null
    }
    await loadTemplates()
  } catch {
    /* 已提示 */
  }
}

// ========== 新增/编辑规则项 ==========
type ItemFormMode = 'create' | 'edit'
const itemDialogVisible = ref(false)
const itemFormMode = ref<ItemFormMode>('create')
const itemSaving = ref(false)
const itemFormRef = ref<FormInstance>()
const itemForm = reactive({
  id: 0,
  link_code: '',
  link_name: '',
  entity_type: '',
  attr_name: '',
  rule_text: '',
  new_rule_text: '',
  supplement_rule: '',
  process_mode: '',
  sample_text: '',
  sort_order: 0,
  status: 1 as number,
})
const itemRules: FormRules = {
  entity_type: [{ required: true, message: '请输入实体类型', trigger: 'blur' }],
}

function resetItemForm(mode: ItemFormMode, item?: RuleItemResp) {
  itemFormMode.value = mode
  itemForm.id = item?.id ?? 0
  itemForm.link_code = item?.link_code ?? ''
  itemForm.link_name = item?.link_name ?? ''
  itemForm.entity_type = item?.entity_type ?? ''
  itemForm.attr_name = item?.attr_name ?? ''
  itemForm.rule_text = item?.rule_text ?? ''
  itemForm.new_rule_text = item?.new_rule_text ?? ''
  itemForm.supplement_rule = item?.supplement_rule ?? ''
  itemForm.process_mode = item?.process_mode ?? ''
  itemForm.sample_text = item?.sample_text ?? ''
  itemForm.sort_order = item?.sort_order ?? 0
  itemForm.status = item?.status ?? 1
}

function openCreateItem() {
  if (!selectedCode.value || !detail.value) {
    ElMessage.warning('请先选择模板')
    return
  }
  resetItemForm('create')
  linkConcepts.value = []
  selectedConceptAttrs.value = []
  loadLinks()
  itemFormRef.value?.clearValidate?.()
  itemDialogVisible.value = true
}

function openEditItem(item: RuleItemResp) {
  resetItemForm('edit', item)
  linkConcepts.value = []
  selectedConceptAttrs.value = []
  loadLinks()
  // 若已有链路，加载链路概念以还原属性下拉
  if (item.link_code) {
    getLinkDetail(item.link_code).then((data) => {
      linkConcepts.value = data.concepts || []
      itemForm.link_name = data.link?.link_name ?? item.link_name ?? ''
      onConceptChange(itemForm.entity_type)
    }).catch(() => { /* 已提示 */ })
  }
  itemFormRef.value?.clearValidate?.()
  itemDialogVisible.value = true
}

async function submitItemForm() {
  const valid = await itemFormRef.value?.validate().catch(() => false)
  if (!valid) return
  itemSaving.value = true
  try {
    const payload = {
      link_code: itemForm.link_code || null,
      link_name: itemForm.link_name || null,
      entity_type: itemForm.entity_type,
      attr_name: itemForm.attr_name || null,
      rule_text: itemForm.rule_text || null,
      new_rule_text: itemForm.new_rule_text || null,
      supplement_rule: itemForm.supplement_rule || null,
      process_mode: itemForm.process_mode || null,
      sample_text: itemForm.sample_text || null,
      sort_order: itemForm.sort_order,
    }
    if (itemFormMode.value === 'create') {
      await addRuleItem({ ...payload, template_code: selectedCode.value })
      ElMessage.success('规则项创建成功')
    } else {
      await updateRuleItem(itemForm.id, { ...payload, status: itemForm.status })
      ElMessage.success('规则项更新成功')
    }
    itemDialogVisible.value = false
    await loadDetail(selectedCode.value)
  } catch {
    /* 已提示 */
  } finally {
    itemSaving.value = false
  }
}

async function toggleItemStatus(item: RuleItemResp) {
  const next = item.status === 1 ? 0 : 1
  try {
    await updateRuleItem(item.id, { status: next })
    ElMessage.success(next === 1 ? '已启用' : '已停用')
    await loadDetail(selectedCode.value)
  } catch {
    /* 已提示 */
  }
}

async function onDeleteItem(item: RuleItemResp) {
  try {
    await ElMessageBox.confirm('确认删除该规则项？删除后不可恢复。', '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteRuleItem(item.id)
    ElMessage.success('规则项删除成功')
    await loadDetail(selectedCode.value)
  } catch {
    /* 已提示 */
  }
}

// ========== xlsx 规则导入 ==========
const importDialogVisible = ref(false)
const importing = ref(false)
const importResult = ref<RuleImportResp | null>(null)
const importForm = reactive({
  xlsxPath: '',
  overwrite: true,
})

function openImportDialog() {
  importResult.value = null
  importForm.xlsxPath = ''
  importForm.overwrite = true
  importDialogVisible.value = true
}

async function submitImport() {
  if (!importForm.xlsxPath.trim()) {
    ElMessage.warning('请输入服务器端 xlsx 文件路径')
    return
  }
  importing.value = true
  try {
    const res = await importRuleXlsx(importForm.xlsxPath.trim(), importForm.overwrite)
    importResult.value = res
    ElMessage.success('规则导入成功')
    // 刷新模板列表，导入可能新增模板
    await loadTemplates()
  } catch {
    /* 已提示 */
  } finally {
    importing.value = false
  }
}

onMounted(() => {
  loadTemplates()
})
</script>

<style scoped>
.rule-layout {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}
.rule-left {
  width: 300px;
  flex-shrink: 0;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
  padding: 12px;
  display: flex;
  flex-direction: column;
  min-height: 420px;
}
.left-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}
.section-title {
  margin: 0;
  font-size: 16px;
  color: #303133;
}
.template-list {
  flex: 1;
  overflow-y: auto;
  min-height: 0;
}
.template-item {
  border: 1px solid #e4e7ed;
  border-radius: 8px;
  padding: 10px 12px;
  margin-bottom: 8px;
  cursor: pointer;
  transition: all 0.15s;
}
.template-item:hover {
  border-color: #409eff;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.15);
}
.template-item.active {
  border-color: #409eff;
  background: #ecf5ff;
}
.tpl-main {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.tpl-name {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tpl-code {
  font-size: 12px;
  color: #909399;
  margin-top: 2px;
}
.tpl-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 4px;
}
.left-pagination {
  display: flex;
  justify-content: center;
  padding-top: 8px;
}
.rule-right {
  flex: 1;
  min-width: 0;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
  padding: 16px;
  min-height: 420px;
}
.detail-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  margin-bottom: 16px;
}
.detail-title {
  margin: 0 0 6px;
  font-size: 18px;
  color: #303133;
}
.detail-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 12px;
}
.detail-desc {
  margin-top: 8px;
  font-size: 13px;
  color: #606266;
}
.items-table {
  width: 100%;
}
.sample-text {
  color: #606266;
  font-size: 12px;
}
.hint {
  font-size: 12px;
  color: #909399;
  line-height: 1.8;
}
.import-result {
  margin-bottom: 12px;
}
</style>
