<template>
  <div class="page-container">
    <PageHeader title="处理任务">
      <el-button type="primary" :icon="Plus" @click="openStartDialog">发起任务</el-button>
      <el-button :icon="Refresh" @click="loadTasks">刷新</el-button>
    </PageHeader>

    <!-- 后台运行进程面板 -->
    <div class="page-card running-panel">
      <div class="running-header">
        <div class="running-title">
          <span class="dot" :class="{ active: runningTasks.length > 0 }" />
          后台运行进程
          <el-tag v-if="runningTasks.length" size="small" type="warning">{{ runningTasks.length }} 个任务执行中</el-tag>
        </div>
        <span class="text-secondary running-sub">后端进程 PID: {{ runningProcess.pid }} · 内存 {{ runningProcess.memory_mb }}MB</span>
      </div>
      <div v-if="runningTasks.length" class="running-list">
        <div v-for="rt in runningTasks" :key="rt.task_id" class="running-item">
          <div class="ri-main">
            <span class="ri-name">{{ rt.task_name || rt.task_id }}</span>
            <el-tag size="small" :type="rt.task_type === 'cut' ? 'info' : 'primary'">{{ rt.task_type === 'cut' ? '切分' : '抽取' }}</el-tag>
            <span class="ri-stage">阶段：{{ stageLabel(rt.stage) }}</span>
            <el-progress :percentage="rtProgress(rt)" :stroke-width="8" style="width: 180px" />
          </div>
          <div class="ri-meta">
            <span class="text-secondary">{{ rt.thread_name }}</span>
            <span class="text-secondary">{{ rt.started_at || '' }}</span>
          </div>
        </div>
      </div>
      <div v-else class="running-empty">当前无后台执行任务</div>
    </div>

    <div class="page-card">
      <!-- 双线 Tab -->
      <el-tabs v-model="activeType" @tab-change="onTypeChange">
        <el-tab-pane label="切分任务" name="cut">
          <TaskTable
            :rows="cutTasks"
            :loading="loading"
            :type="'cut'"
            @stop="onStop"
            @goto="gotoReview"
            @remove="onRemoveTask"
            @retry="onRetry"
          />
        </el-tab-pane>
        <el-tab-pane label="抽取任务" name="extract">
          <TaskTable
            :rows="extractTasks"
            :loading="loading"
            :type="'extract'"
            @stop="onStop"
            @goto="gotoReview"
            @remove="onRemoveTask"
            @retry="onRetry"
          />
        </el-tab-pane>
      </el-tabs>
      <div class="pagination-wrap">
        <el-pagination
          :current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="total, prev, pager, next"
          @current-change="onPageChange"
        />
      </div>
    </div>

    <!-- 发起任务弹窗 -->
    <el-dialog v-model="startDialog.visible" :title="startDialog.title" width="560px" destroy-on-close>
      <el-form :model="startForm" label-width="100px" @submit.prevent>
        <el-form-item label="任务类型">
          <el-radio-group v-model="startForm.task_type" @change="onTaskTypeRadio">
            <el-radio value="cut">切分任务</el-radio>
            <el-radio value="extract">抽取任务</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="执行模式">
          <el-radio-group v-model="startForm.mode">
            <el-radio value="single">单任务</el-radio>
            <el-radio value="plan">流水线（依次执行）</el-radio>
          </el-radio-group>
          <div v-if="startForm.mode === 'plan'" class="plan-hint">
            流水线模式：当前任务完成后自动创建并执行下一任务
          </div>
        </el-form-item>
        <el-form-item label="文件" required>
          <el-select
            v-model="startForm.file_id"
            filterable
            placeholder="选择要处理的文件"
            style="width: 100%"
            :loading="fileLoading"
            @change="onFileChange"
          >
            <el-option v-for="f in files" :key="f.file_id" :value="f.file_id" :label="f.file_name" />
          </el-select>
        </el-form-item>

        <el-form-item label="任务名称" required>
          <el-input v-model="startForm.task_name" placeholder="任务名称（默认文件名+时间戳）" />
        </el-form-item>

        <!-- 流水线步骤选择 -->
        <el-form-item v-if="startForm.mode === 'plan'" label="执行步骤" required>
          <el-select
            v-model="startForm.steps"
            multiple
            placeholder="选择执行步骤（按选择顺序执行）"
            style="width: 100%"
          >
            <el-option value="cut" label="① 切分任务" />
            <el-option value="extract" label="② 抽取任务" />
          </el-select>
          <div v-if="startForm.steps.length" class="plan-hint">
            执行顺序：
            <el-tag v-for="s in startForm.steps" :key="s" size="small" class="plan-step-tag">
              {{ s === 'cut' ? '切分' : '抽取' }}
            </el-tag>
          </div>
        </el-form-item>

        <!-- 切分线表单 -->
        <template v-if="startForm.task_type === 'cut'">
          <el-form-item label="切分规则模板">
            <el-select
              v-model="startForm.split_template"
              clearable
              filterable
              placeholder="选择切分规则模板（可选）"
              style="width: 100%"
            >
              <el-option v-for="t in cutTemplates" :key="t.template_code" :value="t.template_code" :label="t.template_name" />
            </el-select>
            <div class="plan-hint">不选模板时使用下方手动切分策略</div>
          </el-form-item>
          <el-form-item label="切分策略" required>
            <el-radio-group v-model="startForm.split_rule">
              <el-radio value="auto">自动（优先一级标题）</el-radio>
              <el-radio value="h1">按一级标题</el-radio>
              <el-radio value="h2">按二级标题</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="Schema链路">
            <el-select v-model="startForm.link_codes" multiple clearable placeholder="可选，关联链路概念（可多选）" style="width: 100%">
              <el-option v-for="l in links" :key="l.link_code" :value="l.link_code" :label="l.link_name" />
            </el-select>
          </el-form-item>
        </template>

        <!-- 抽取线表单 -->
        <template v-else>
          <el-form-item label="消歧项" required>
            <el-input v-model="startForm.disambiguation" placeholder="消歧项（必填），用于实体冲突判断，如：2024年第1期机务案例" />
            <div class="plan-hint">抽取实体与 Neo4j 已有实体通过「消歧项 + 实体名称」区分</div>
          </el-form-item>
          <el-form-item label="抽取模板" required>
            <el-select
              v-model="startForm.extract_template"
              filterable
              placeholder="选择抽取规则模板（必填）"
              style="width: 100%"
            >
              <el-option v-for="t in extractTemplates" :key="t.template_code" :value="t.template_code" :label="t.template_name" />
            </el-select>
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="startDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="startDialog.saving" @click="submitStart">开始</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/common/PageHeader.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import TaskTable from './ProcessTaskTable.vue'
import { listFiles, getFile } from '@/api/file'
import { listLinks, getLinkDetail } from '@/api/schema'
import { listTemplates } from '@/api/rule'
import { startCutTask, startExtractTask, stopTask, listProcessTasks, createProcessPlan, deleteProcessTask, retryProcessTask, listRunningTasks, type RunningTask } from '@/api/process'
import type { ProcessTaskResp } from '@/types/process'
import type { FileListResp } from '@/types/file'
import type { LinkResp } from '@/types/schema'
import type { RuleTemplateResp } from '@/types/rule'

const route = useRoute()

const activeType = ref<'cut' | 'extract'>('cut')
const cutTasks = ref<ProcessTaskResp[]>([])
const extractTasks = ref<ProcessTaskResp[]>([])
const loading = ref(false)
const page = ref(1)
const pageSize = 10
const total = ref(0)

// 发起弹窗
const startDialog = reactive({ visible: false, saving: false, title: '发起处理任务' })
const startForm = reactive<{
  task_type: 'cut' | 'extract'
  mode: 'single' | 'plan'
  steps: ('cut' | 'extract')[]
  file_id: string
  task_name: string
  split_rule: 'auto' | 'h1' | 'h2'
  split_template: string
  link_codes: string[]
  extract_template: string
  disambiguation: string
}>({
  task_type: 'cut',
  mode: 'single',
  steps: [],
  file_id: '',
  task_name: '',
  split_rule: 'auto',
  split_template: '',
  link_codes: [],
  extract_template: '',
  disambiguation: '',
})

// 选项数据
const files = ref<FileListResp[]>([])
const fileLoading = ref(false)
const links = ref<LinkResp[]>([])
const cutTemplates = ref<RuleTemplateResp[]>([])
const extractTemplates = ref<RuleTemplateResp[]>([])
const linkConcepts = ref<string[]>([])

const rows = computed(() => (activeType.value === 'cut' ? cutTasks.value : extractTasks.value))

async function loadFiles() {
  fileLoading.value = true
  try {
    const res = await listFiles({ page: 1, page_size: 100 })
    files.value = res.items || []
  } catch { /* 已提示 */ } finally {
    fileLoading.value = false
  }
}

async function loadLinks() {
  try {
    const res = await listLinks()
    links.value = res.links || []
  } catch { /* 已提示 */ }
}

async function loadTemplates() {
  try {
    const [cutRes, extractRes] = await Promise.all([
      listTemplates(1, 100, 'cut'),
      listTemplates(1, 100, 'extract'),
    ])
    cutTemplates.value = cutRes.items || []
    extractTemplates.value = extractRes.items || []
  } catch { /* 已提示 */ }
}

async function loadTasks() {
  loading.value = true
  try {
    const res = await listProcessTasks({ page: page.value, page_size: pageSize, task_type: activeType.value })
    if (activeType.value === 'cut') cutTasks.value = res.items || []
    else extractTasks.value = res.items || []
    total.value = res.total
  } catch { /* 已提示 */ } finally {
    loading.value = false
  }
}

function onTypeChange() {
  page.value = 1
  loadTasks()
}

function onPageChange(p: number) {
  page.value = p
  loadTasks()
}

function openStartDialog() {
  startForm.task_type = 'cut'
  startForm.mode = 'single'
  startForm.steps = []
  startForm.file_id = ''
  startForm.task_name = ''
  startForm.split_rule = 'auto'
  startForm.split_template = ''
  startForm.link_codes = []
  startForm.extract_template = ''
  startForm.disambiguation = ''
  linkConcepts.value = []
  // 支持从文件详情页跳转预选
  const qid = typeof route.query.file_id === 'string' ? route.query.file_id : undefined
  if (qid) {
    startForm.file_id = qid
    if (!files.value.some((f) => f.file_id === qid)) {
      getFile(qid).then((d) => {
        files.value = [d, ...files.value]
        fillDefaultTaskName(d.file_name)
      }).catch(() => {})
    } else {
      const f = files.value.find((x) => x.file_id === qid)
      if (f) fillDefaultTaskName(f.file_name)
    }
  }
  startDialog.title = '发起处理任务'
  startDialog.visible = true
}

/** 选择文件后自动填充默认任务名称：文件名_时间戳 */
function onFileChange(fileId?: string) {
  if (!fileId) return
  const f = files.value.find((x) => x.file_id === fileId)
  if (f) fillDefaultTaskName(f.file_name)
}

function fillDefaultTaskName(fileName: string) {
  const ts = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  const stamp = `${ts.getFullYear()}${pad(ts.getMonth() + 1)}${pad(ts.getDate())}_${pad(ts.getHours())}${pad(ts.getMinutes())}`
  startForm.task_name = `${fileName}_${stamp}`
}

function onTaskTypeRadio() {
  linkConcepts.value = []
  if (!cutTemplates.value.length && !extractTemplates.value.length) loadTemplates()
}

async function onLinkForExtract(linkCodes?: string[]) {
  linkConcepts.value = []
  if (!linkCodes || !linkCodes.length) return
  try {
    const conceptSet = new Set<string>()
    for (const code of linkCodes) {
      const res = await getLinkDetail(code)
      ;(res.concepts || []).forEach((c) => conceptSet.add(c.type_name))
    }
    linkConcepts.value = [...conceptSet]
  } catch { /* 已提示 */ }
}

async function submitStart() {
  if (!startForm.file_id) {
    ElMessage.warning('请选择文件')
    return
  }
  if (!startForm.task_name.trim()) {
    ElMessage.warning('请输入任务名称')
    return
  }
  if (startForm.mode === 'plan') {
    if (!startForm.steps.length) {
      ElMessage.warning('请选择至少一个执行步骤')
      return
    }
    const needExtract = startForm.steps.includes('extract')
    if (needExtract && !startForm.disambiguation.trim()) {
      ElMessage.warning('流水线含抽取任务，请填写消歧项')
      return
    }
    if (needExtract && !startForm.extract_template) {
      ElMessage.warning('流水线含抽取任务，请选择抽取规则模板')
      return
    }
  } else if (startForm.task_type === 'cut') {
    if (!startForm.split_rule) {
      ElMessage.warning('请选择切分规则')
      return
    }
  } else {
    if (!startForm.disambiguation.trim()) {
      ElMessage.warning('请填写消歧项')
      return
    }
    if (!startForm.extract_template) {
      ElMessage.warning('请选择抽取规则模板')
      return
    }
  }
  startDialog.saving = true
  try {
    if (startForm.mode === 'plan') {
      await createProcessPlan({
        file_id: startForm.file_id,
        task_name: startForm.task_name,
        steps: startForm.steps,
        split_rule: startForm.split_rule,
        split_template: startForm.split_template || null,
        link_codes: startForm.link_codes.length ? startForm.link_codes : null,
        extract_template: startForm.extract_template || null,
        disambiguation: startForm.disambiguation,
      })
      ElMessage.success('流水线已创建，异步执行中')
    } else if (startForm.task_type === 'cut') {
      await startCutTask({
        file_id: startForm.file_id,
        task_name: startForm.task_name,
        split_rule: startForm.split_rule,
        split_template: startForm.split_template || null,
      })
      ElMessage.success('切分任务已发起，异步执行中')
    } else {
      await startExtractTask({
        file_id: startForm.file_id,
        task_name: startForm.task_name,
        disambiguation: startForm.disambiguation,
        extract_template: startForm.extract_template,
      })
      ElMessage.success('抽取任务已发起，异步执行中')
    }
    // 异步执行：立即关闭弹窗，回到任务列表页
    startDialog.visible = false
    activeType.value = startForm.mode === 'plan' ? 'cut' : startForm.task_type
    page.value = 1
    await loadTasks()
  } catch { /* 已提示 */ } finally {
    startDialog.saving = false
  }
}

async function onStop(task: ProcessTaskResp) {
  try {
    await ElMessageBox.confirm(`确认停止任务「${task.task_id}」吗？停止后该任务不再流转。`, '停止任务', {
      type: 'warning',
      confirmButtonText: '停止',
      cancelButtonText: '取消',
    })
  } catch { return }
  try {
    await stopTask(task.task_id)
    ElMessage.success('任务已停止')
    await loadTasks()
  } catch { /* 已提示 */ }
}

async function onRemoveTask(task: ProcessTaskResp) {
  try {
    await ElMessageBox.confirm(`确认删除任务「${task.task_name || task.task_id}」吗？删除后不可恢复。`, '删除任务', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch { return }
  try {
    await deleteProcessTask(task.task_id)
    ElMessage.success('任务已删除')
    await loadTasks()
  } catch { /* 已提示 */ }
}

async function onRetry(task: ProcessTaskResp) {
  try {
    await ElMessageBox.confirm(`确认重新执行任务「${task.task_name || task.task_id}」吗？将复用原配置重新切分/抽取。`, '重新执行', {
      type: 'warning',
      confirmButtonText: '重新执行',
      cancelButtonText: '取消',
    })
  } catch { return }
  try {
    await retryProcessTask(task.task_id)
    ElMessage.success('任务已重新执行')
    await loadTasks()
  } catch { /* 已提示 */ }
}

/* ---------- 后台运行进程 ---------- */
const runningProcess = reactive<{ pid: number; name: string; cmdline: string; memory_mb: number }>({ pid: 0, name: '', cmdline: '', memory_mb: 0 })
const runningTasks = ref<RunningTask[]>([])
let runningTimer: ReturnType<typeof setInterval> | null = null

function stageLabel(s?: string | null): string {
  return {
    preprocess: '文件前处理', cut: '切分中', embed_upload: '入库中',
    extract: '抽取中', conflict: '冲突检测', organize: '整理中',
    cut_done: '待审核', extract_done: '待审核', import_done: '已入库',
    done: '完成', failed: '失败', rejected: '已驳回',
  }[s || ''] || s || '-'
}

function rtProgress(t: RunningTask): number {
  const p = t.progress || {}
  const stages = t.task_type === 'cut' ? ['preprocess', 'cut'] : ['preprocess', 'extract', 'conflict', 'organize']
  if (!stages.length) return 0
  return Math.min(100, Math.round(stages.reduce((a, s) => a + Number(p[s] || 0), 0) / stages.length))
}

async function loadRunning() {
  try {
    const res = await listRunningTasks()
    runningProcess.pid = res.process?.pid ?? 0
    runningProcess.name = res.process?.name ?? ''
    runningProcess.cmdline = res.process?.cmdline ?? ''
    runningProcess.memory_mb = res.process?.memory_mb ?? 0
    const prevCount = runningTasks.value.length
    runningTasks.value = res.running_tasks || []
    // 运行任务数量变化时刷新任务列表
    if (runningTasks.value.length !== prevCount) loadTasks()
  } catch { /* 已提示 */ }
}

function gotoReview(task: ProcessTaskResp) {
  const base = task.task_type === 'cut' ? '/cut' : '/extraction'
  window.open(`${base}?doc_id=${task.file_id}`, '_blank')
}

onMounted(() => {
  loadTasks()
  loadFiles()
  loadLinks()
  loadTemplates()
  loadRunning()
  runningTimer = setInterval(loadRunning, 3000)
})

onBeforeUnmount(() => {
  if (runningTimer) clearInterval(runningTimer)
})
</script>

<style scoped>
.pagination-wrap {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.link-concepts {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.plan-hint {
  font-size: 12px;
  color: #909399;
  line-height: 1.8;
  margin-top: 4px;
}
.plan-step-tag {
  margin-right: 4px;
}
.running-panel {
  margin-bottom: 16px;
}
.running-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.running-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #c0c4cc;
}
.dot.active {
  background: #e6a23c;
  animation: pulse 1.2s infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}
.running-sub {
  font-size: 12px;
}
.running-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.running-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  padding: 8px 12px;
  background: #fafbfc;
}
.ri-main {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.ri-name {
  font-size: 13px;
  font-weight: 500;
  color: #303133;
}
.ri-stage {
  font-size: 12px;
  color: #606266;
}
.ri-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 11px;
  align-items: flex-end;
}
.running-empty {
  font-size: 13px;
  color: #909399;
  padding: 8px 0;
}
</style>
