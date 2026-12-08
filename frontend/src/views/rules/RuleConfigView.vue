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
        <div class="category-filter">
          <el-radio-group v-model="categoryFilter" size="small" @change="onCategoryChange">
            <el-radio-button value="">全部</el-radio-button>
            <el-radio-button value="extract">抽取规则</el-radio-button>
            <el-radio-button value="cut">切分规则</el-radio-button>
          </el-radio-group>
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
            <div class="tpl-tags">
              <el-tag :type="t.rule_category === 'cut' ? 'warning' : 'primary'" size="small" effect="plain">
                {{ t.rule_category === 'cut' ? '切分规则' : '抽取规则' }}
              </el-tag>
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
            <el-button type="primary" size="small" :icon="Plus" @click="openCreateItem">添加规则</el-button>
          </div>
          <div v-loading="itemsLoading" class="entity-groups">
            <el-empty v-if="!itemsLoading && groupedItems.length === 0" description="尚未添加任何规则，点击右上角「添加规则」从 schema 实体开始配置" :image-size="70" />
            <div v-for="group in groupedItems" :key="group.entity_type" class="entity-group">
              <div class="entity-group-header">
                <span class="entity-name">{{ group.entity_type }}</span>
                <el-tag v-if="group.entity_type_code" size="small" type="info">{{ group.entity_type_code }}</el-tag>
                <el-tag v-if="group.link_name" size="small" type="warning">{{ group.link_name }}</el-tag>
                <span class="entity-count">{{ group.items.length }} 条属性规则</span>
              </div>
              <el-table :data="group.items" border size="small" class="items-table">
                <el-table-column label="属性" min-width="120" show-overflow-tooltip>
                  <template #default="{ row }">
                    <span v-if="row.attr_name">{{ row.attr_name }}</span>
                    <el-tag v-else size="small" type="primary">实体本身</el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="规则类型" width="90" align="center">
                  <template #default="{ row }">
                    <el-tag :type="ruleTypeTagType(row.rule_type)" size="small">{{ ruleTypeLabel(row.rule_type) }}</el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="规则内容" min-width="220">
                  <template #default="{ row }">
                    <el-tooltip :content="row.rule_text || '-'" placement="top" :disabled="!row.rule_text">
                      <span class="sample-text">{{ truncate(row.rule_text, 50) || '-' }}</span>
                    </el-tooltip>
                  </template>
                </el-table-column>
                <el-table-column label="补充规则" min-width="120">
                  <template #default="{ row }">
                    <el-tooltip :content="row.supplement_rule || '-'" placement="top" :disabled="!row.supplement_rule">
                      <span class="sample-text">{{ truncate(row.supplement_rule, 30) || '-' }}</span>
                    </el-tooltip>
                  </template>
                </el-table-column>
                <el-table-column label="示例文本" min-width="120">
                  <template #default="{ row }">
                    <el-tooltip :content="row.sample_text || '-'" placement="top" :disabled="!row.sample_text">
                      <span class="sample-text">{{ truncate(row.sample_text, 30) || '-' }}</span>
                    </el-tooltip>
                  </template>
                </el-table-column>
                <el-table-column label="启用" width="80" align="center">
                  <template #default="{ row }">
                    <el-switch
                      :model-value="row.status === 1"
                      @change="(v: boolean | string | number) => toggleItemStatus(row)"
                    />
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="120" align="center">
                  <template #default="{ row }">
                    <el-button link type="primary" size="small" @click="openEditItem(row)">编辑</el-button>
                    <el-button link type="danger" size="small" @click="onDeleteItem(row)">删除</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </div>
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
        <el-form-item label="规则类别" prop="rule_category">
          <el-radio-group v-model="templateForm.rule_category">
            <el-radio value="extract">抽取规则</el-radio>
            <el-radio value="cut">切分规则</el-radio>
          </el-radio-group>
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
        <el-form-item label="Schema链路" prop="link_code" v-if="selectedCategory === 'extract'">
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

        <!-- 抽取模板：概念 + 属性 -->
        <template v-if="selectedCategory === 'extract'">
          <el-form-item label="实体类型" prop="entity_type_code">
            <el-select
              v-model="itemForm.entity_type_code"
              placeholder="从 schema 中选择实体类型（必填）"
              filterable
              :loading="schemaEntitiesLoading"
              @change="onSchemaEntityChange"
            >
              <el-option
                v-for="e in schemaEntities"
                :key="e.type_code"
                :value="e.type_code"
                :label="e.type_name"
              >
                <span>{{ e.type_name }}</span>
                <span class="text-secondary">（{{ e.type_code }}）</span>
              </el-option>
            </el-select>
          </el-form-item>
          <el-form-item label="属性" prop="attr_name">
            <el-select
              v-model="itemForm.attr_name"
              placeholder="选择该实体的属性（留空表示实体本身）"
              clearable
              filterable
              :disabled="!schemaEntityAttrs.length"
            >
              <el-option v-for="a in schemaEntityAttrs" :key="a" :value="a" :label="a" />
            </el-select>
          </el-form-item>
          <el-form-item label="规则类型" prop="rule_type">
            <el-radio-group v-model="itemForm.rule_type">
              <el-radio value="prompt">模型提示词</el-radio>
              <el-radio value="regex">正则匹配</el-radio>
              <el-radio value="image">图片</el-radio>
            </el-radio-group>
          </el-form-item>
        </template>

        <!-- 切分模板：标题种类 + 正则 -->
        <template v-else>
          <el-form-item label="标题种类" prop="attr_name" required>
            <el-select v-model="itemForm.attr_name" placeholder="选择切分标题种类" style="width: 100%">
              <el-option value="auto" label="自动（优先一级标题）" />
              <el-option value="h1" label="一级标题" />
              <el-option value="h2" label="二级标题" />
            </el-select>
          </el-form-item>
          <el-form-item label="正则表达式" prop="rule_text">
            <el-input v-model="itemForm.rule_text" type="textarea" :rows="2" placeholder="可选，按正则切分（如：^第\d+章）" />
          </el-form-item>
          <el-input v-model="itemForm.entity_type" type="hidden" />
          <el-form-item label="切分预览">
            <div class="split-preview-wrap">
              <div class="preview-row">
                <el-select v-model="previewFileId" filterable placeholder="选择要预览的文件" size="small" style="width: 220px">
                  <el-option v-for="f in previewFiles" :key="f.file_id" :value="f.file_id" :label="f.file_name" />
                </el-select>
                <el-button size="small" type="primary" :loading="previewing" @click="doSplitPreview">预览切分</el-button>
              </div>
              <div v-if="previewSegments.length" class="preview-result">
                <div class="preview-count">共 {{ previewTotal }} 个片段</div>
                <div class="preview-list">
                  <div v-for="(seg, i) in previewSegments" :key="i" class="preview-seg">
                    <div class="seg-title">{{ seg.title || '（无标题）' }} <span class="seg-len">{{ seg.length }}字</span></div>
                    <div class="seg-content">{{ seg.content_preview }}</div>
                  </div>
                </div>
              </div>
              <div v-else-if="previewed" class="preview-empty">未切分出片段，请调整正则或标题种类</div>
            </div>
          </el-form-item>
        </template>
        <el-form-item v-if="selectedCategory === 'extract'" label="规则内容" prop="rule_text">
          <el-input
            v-model="itemForm.rule_text"
            type="textarea"
            :rows="itemForm.rule_type === 'regex' ? 1 : 3"
            :placeholder="itemForm.rule_type === 'regex' ? '请输入正则表达式，如：现象描述[:：]\\s*([^。；;]+)' : itemForm.rule_type === 'image' ? '请输入图片抽取说明（可选）' : '请输入抽取提示词规则，如：从『问题描述』中抽取故障现象，短语化输出'"
          />
        </el-form-item>
        <el-form-item v-if="selectedCategory === 'extract'" label="补充规则" prop="supplement_rule">
          <el-input v-model="itemForm.supplement_rule" type="textarea" :rows="2" placeholder="请输入补充抽取规则（可选）" />
        </el-form-item>
        <el-form-item v-if="selectedCategory === 'extract'" label="示例文本" prop="sample_text">
          <el-input v-model="itemForm.sample_text" type="textarea" :rows="3" placeholder="请输入示例文本（可选，用于 few-shot 对齐）" />
        </el-form-item>
        <el-form-item label="排序" prop="sort_order">
          <el-input-number v-model="itemForm.sort_order" :min="0" :max="9999" />
        </el-form-item>
        <el-form-item v-if="itemFormMode === 'edit'" label="启用" prop="status">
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
import { ref, reactive, computed, onMounted } from 'vue'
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
  splitPreview,
} from '@/api/rule'
import { listLinks, getLinkDetail, getSchema } from '@/api/schema'
import { listFiles } from '@/api/file'
import type { RuleTemplateResp, RuleItemResp, RuleTemplateDetail, RuleImportResp } from '@/types/rule'
import type { LinkResp, EntityTypeResp } from '@/types/schema'
import type { FileListResp } from '@/types/file'

// ========== Schema 实体 / 链路（规则项选择） ==========
const links = ref<LinkResp[]>([])
const linksLoading = ref(false)
const schemaEntities = ref<EntityTypeResp[]>([])
const schemaEntitiesLoading = ref(false)
const schemaEntityAttrs = ref<string[]>([])

/* ---------- 切分预览 ---------- */
const previewFiles = ref<FileListResp[]>([])
const previewFileId = ref('')
const previewSegments = ref<{ title: string; content_preview: string; length: number }[]>([])
const previewTotal = ref(0)
const previewing = ref(false)
const previewed = ref(false)

async function loadPreviewFiles() {
  try {
    const res = await listFiles({ page: 1, page_size: 100 })
    previewFiles.value = res.items || []
  } catch { /* 已提示 */ }
}

async function doSplitPreview() {
  if (!previewFileId.value) {
    ElMessage.warning('请先选择要预览的文件')
    return
  }
  previewing.value = true
  previewed.value = false
  try {
    const res = await splitPreview(
      previewFileId.value,
      itemForm.attr_name || 'auto',
      itemForm.rule_text || null,
      30,
    )
    previewSegments.value = res.segments || []
    previewTotal.value = res.total || 0
    previewed.value = true
  } catch { /* 已提示 */ } finally {
    previewing.value = false
  }
}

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

async function loadSchemaEntities() {
  schemaEntitiesLoading.value = true
  try {
    const data = await getSchema()
    schemaEntities.value = (data.entity_types || []).filter(e => e.type_code)
  } catch {
    /* 已提示 */
  } finally {
    schemaEntitiesLoading.value = false
  }
}

async function onLinkChange(linkCode?: string) {
  itemForm.link_name = ''
  if (!linkCode) return
  try {
    const data = await getLinkDetail(linkCode)
    itemForm.link_name = data.link?.link_name ?? ''
  } catch {
    /* 已提示 */
  }
}

function onSchemaEntityChange(typeCode?: string) {
  schemaEntityAttrs.value = []
  itemForm.attr_name = ''
  if (!typeCode) return
  const entity = schemaEntities.value.find(e => e.type_code === typeCode)
  if (entity) {
    schemaEntityAttrs.value = (entity.attributes || []).map(a => a.attribute_name)
    itemForm.entity_type = entity.type_name
  }
}

function ruleTypeLabel(type?: string | null): string {
  return { regex: '正则匹配', prompt: '模型提示词', image: '图片' }[type || 'prompt'] || '模型提示词'
}

function ruleTypeTagType(type?: string | null): 'primary' | 'success' | 'warning' | 'info' {
  const tag: Record<string, 'primary' | 'success' | 'warning' | 'info'> = {
    regex: 'success',
    prompt: 'primary',
    image: 'warning',
  }
  return tag[type || 'prompt'] || 'primary'
}

// ========== 模板列表（左侧） ==========
const templates = ref<RuleTemplateResp[]>([])
const categoryFilter = ref<'extract' | 'cut' | ''>('')
const page = ref(1)
const pageSize = 10
const total = ref(0)
const templatesLoading = ref(false)
const selectedCode = ref('')
const detail = ref<RuleTemplateDetail | null>(null)
const itemsLoading = ref(false)

/** 当前选中模板的规则类别（extract-抽取 / cut-切分） */
const selectedCategory = computed<'extract' | 'cut'>(() => detail.value?.template?.rule_category || 'extract')

/** 按实体类型分组的规则项列表（用于右侧分组展示） */
const groupedItems = computed(() => {
  const items = detail.value?.items || []
  const groups: { entity_type: string; entity_type_code: string | null; link_name: string | null; items: RuleItemResp[] }[] = []
  const seen = new Map<string, typeof groups[number]>()
  for (const item of items) {
    const key = item.entity_type || '未命名实体'
    let group = seen.get(key)
    if (!group) {
      group = {
        entity_type: key,
        entity_type_code: item.entity_type_code ?? null,
        link_name: item.link_name ?? null,
        items: [],
      }
      seen.set(key, group)
      groups.push(group)
    }
    group.items.push(item)
  }
  return groups
})

async function loadTemplates() {
  templatesLoading.value = true
  try {
    const data = await listTemplates(page.value, pageSize, categoryFilter.value || undefined)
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

function onCategoryChange() {
  page.value = 1
  selectedCode.value = ''
  detail.value = null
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
  rule_category: 'extract' as 'extract' | 'cut',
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
  templateForm.rule_category = t?.rule_category ?? 'extract'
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
        rule_category: templateForm.rule_category,
        description: templateForm.description || null,
      })
      ElMessage.success('模板创建成功')
      // 新建后回到第一页刷新，便于看到新模板
      page.value = 1
      await loadTemplates()
    } else {
      await updateTemplate(templateForm.template_code, {
        template_name: templateForm.template_name,
        rule_category: templateForm.rule_category,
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
  entity_type_code: '',
  attr_name: '',
  rule_text: '',
  new_rule_text: '',
  supplement_rule: '',
  process_mode: '',
  rule_type: 'prompt' as string,
  sample_text: '',
  sort_order: 0,
  status: 1 as number,
})
const itemRules: FormRules = {
  entity_type_code: [{ required: true, message: '请从 schema 中选择实体类型', trigger: 'change' }],
}

function resetItemForm(mode: ItemFormMode, item?: RuleItemResp) {
  itemFormMode.value = mode
  itemForm.id = item?.id ?? 0
  itemForm.link_code = item?.link_code ?? ''
  itemForm.link_name = item?.link_name ?? ''
  itemForm.entity_type = item?.entity_type ?? ''
  itemForm.entity_type_code = item?.entity_type_code ?? ''
  itemForm.attr_name = item?.attr_name ?? ''
  itemForm.rule_text = item?.rule_text ?? ''
  itemForm.new_rule_text = item?.new_rule_text ?? ''
  itemForm.supplement_rule = item?.supplement_rule ?? ''
  itemForm.process_mode = item?.process_mode ?? ''
  itemForm.rule_type = item?.rule_type ?? 'prompt'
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
  schemaEntityAttrs.value = []
  previewSegments.value = []
  previewed.value = false
  previewFileId.value = ''
  loadLinks()
  loadSchemaEntities()
  if (selectedCategory.value === 'cut') loadPreviewFiles()
  itemFormRef.value?.clearValidate?.()
  itemDialogVisible.value = true
}

function openEditItem(item: RuleItemResp) {
  resetItemForm('edit', item)
  schemaEntityAttrs.value = []
  loadLinks()
  loadSchemaEntities()
  // 若已有 entity_type_code，加载该实体属性以还原属性下拉
  if (item.entity_type_code) {
    getSchema().then((data) => {
      const entity = (data.entity_types || []).find(e => e.type_code === item.entity_type_code)
      if (entity) {
        schemaEntityAttrs.value = (entity.attributes || []).map(a => a.attribute_name)
      }
    }).catch(() => { /* 已提示 */ })
  } else if (item.link_code) {
    // 兼容旧数据：无 entity_type_code 时尝试按链路还原
    getLinkDetail(item.link_code).then((data) => {
      itemForm.link_name = data.link?.link_name ?? item.link_name ?? ''
    }).catch(() => { /* 已提示 */ })
  }
  itemFormRef.value?.clearValidate?.()
  itemDialogVisible.value = true
}

async function submitItemForm() {
  const valid = await itemFormRef.value?.validate().catch(() => false)
  if (!valid) return
  const isCut = selectedCategory.value === 'cut'
  if (!isCut && !itemForm.entity_type_code) {
    ElMessage.warning('请从 schema 中选择实体类型')
    return
  }
  itemSaving.value = true
  try {
    const payload = {
      link_code: isCut ? null : (itemForm.link_code || null),
      link_name: isCut ? null : (itemForm.link_name || null),
      // 切分模板规则项：entity_type 固定 "split"，attr_name=标题种类，rule_text=正则
      entity_type: isCut ? 'split' : itemForm.entity_type,
      entity_type_code: isCut ? null : (itemForm.entity_type_code || null),
      attr_name: itemForm.attr_name || null,
      rule_text: itemForm.rule_text || null,
      new_rule_text: itemForm.new_rule_text || null,
      supplement_rule: itemForm.supplement_rule || null,
      process_mode: itemForm.process_mode || null,
      rule_type: itemForm.rule_type || 'prompt',
      sample_text: itemForm.sample_text || null,
      sort_order: itemForm.sort_order,
    }
    if (itemFormMode.value === 'create') {
      await addRuleItem({ ...payload, template_code: selectedCode.value })
      ElMessage.success('规则创建成功')
    } else {
      await updateRuleItem(itemForm.id, { ...payload, status: itemForm.status })
      ElMessage.success('规则更新成功')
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
.entity-groups {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.entity-group {
  border: 1px solid #e4e7ed;
  border-radius: 8px;
  overflow: hidden;
}
.entity-group-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: #f5f7fa;
  border-bottom: 1px solid #e4e7ed;
}
.entity-name {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}
.entity-count {
  margin-left: auto;
  font-size: 12px;
  color: #909399;
}
.split-preview-wrap {
  width: 100%;
}
.preview-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.preview-result {
  margin-top: 8px;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 8px;
  max-height: 260px;
  overflow-y: auto;
}
.preview-count {
  font-size: 12px;
  color: #409eff;
  margin-bottom: 6px;
}
.preview-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.preview-seg {
  border: 1px solid #f0f0f0;
  border-radius: 4px;
  padding: 4px 8px;
}
.seg-title {
  font-size: 12px;
  font-weight: 600;
  color: #303133;
}
.seg-len {
  font-size: 11px;
  color: #909399;
  font-weight: normal;
}
.seg-content {
  font-size: 12px;
  color: #606266;
  margin-top: 2px;
}
.preview-empty {
  margin-top: 8px;
  font-size: 12px;
  color: #909399;
}
</style>
