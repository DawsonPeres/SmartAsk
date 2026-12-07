<!-- eslint-disable -->
<template>
  <div class="page-container">
    <PageHeader title="文件库">
      <el-button type="primary" :icon="UploadFilled" @click="openUploadDialog">上传文件</el-button>
    </PageHeader>

    <div class="file-layout">
      <!-- 左侧目录树 -->
      <div class="page-card dir-panel" :class="{ 'dir-collapsed': dirCollapsed }">
        <div class="dir-header">
          <div class="dir-title">
            <el-icon><Folder /></el-icon>
            <span v-if="!dirCollapsed">目录树</span>
          </div>
          <div class="dir-actions">
            <el-tooltip v-if="!dirCollapsed" content="新建目录" placement="top">
              <el-button size="small" :icon="FolderAdd" @click="openDirDialog" />
            </el-tooltip>
            <el-tooltip :content="dirCollapsed ? '展开目录' : '收起目录'" placement="top">
              <el-button size="small" :icon="dirCollapsed ? Expand : Fold" @click="dirCollapsed = !dirCollapsed" />
            </el-tooltip>
          </div>
        </div>
        <div v-if="!dirCollapsed" class="dir-body" v-loading="dirLoading">
          <el-tree
            :data="treeData"
            :props="{ label: 'name', children: 'children' }"
            node-key="directory_id"
            highlight-current
            :current-node-key="currentDirId"
            default-expand-all
            @node-click="onNodeClick"
            @node-contextmenu="onNodeContextMenu"
          />
        </div>
      </div>

      <!-- 右侧文件表格 -->
      <div class="page-card table-panel">
        <div class="toolbar">
          <el-input
            v-model="keyword"
            placeholder="搜索文件名"
            clearable
            style="width: 220px"
            @keyup.enter="handleSearch"
            @clear="handleSearch"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
          <el-select
            v-model="typeFilter"
            placeholder="文件类型"
            clearable
            style="width: 150px"
            @change="handleSearch"
          >
            <el-option v-for="t in typeOptions" :key="t.value" :value="t.value" :label="t.label" />
          </el-select>
          <el-button type="primary" :icon="Search" @click="handleSearch">搜索</el-button>
          <el-button :icon="Refresh" @click="handleReset">重置</el-button>
          <div class="toolbar-spacer" />
          <el-button
            v-if="selectedRows.length > 0"
            type="danger"
            :icon="Delete"
            :loading="deleting"
            @click="handleBatchDelete"
          >
            删除所选（{{ selectedRows.length }}）
          </el-button>
        </div>

        <el-table
          :data="files"
          row-key="file_id"
          v-loading="loading"
          max-height="calc(100vh - 280px)"
          @selection-change="onSelectionChange"
        >
          <el-table-column type="selection" width="48" />
          <el-table-column label="文件名" min-width="280">
            <template #default="{ row }">
              <div class="file-name-cell" @click="goDetail(row)">
                <el-icon class="file-type-icon" :style="{ color: TYPE_META[row.file_type as FileType].color }">
                  <component :is="TYPE_META[row.file_type as FileType].icon" />
                </el-icon>
                <span class="file-name" :title="row.file_name">{{ row.file_name }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="类型" width="110">
            <template #default="{ row }">
              <span class="text-secondary">{{ TYPE_META[row.file_type as FileType].label }}</span>
            </template>
          </el-table-column>
          <el-table-column label="大小" width="110">
            <template #default="{ row }">{{ formatBytes(row.file_size) }}</template>
          </el-table-column>
          <el-table-column label="状态" width="100">
            <template #default="{ row }"><StatusTag kind="file" :value="row.status" /></template>
          </el-table-column>
          <el-table-column label="创建时间" width="170">
            <template #default="{ row }">{{ formatDateTime(row.create_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="140" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="goDetail(row)">详情</el-button>
              <el-button
                link
                type="primary"
                size="small"
                :loading="downloadingId === row.file_id"
                @click="handleDownload(row)"
              >下载</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <EmptyState description="暂无文件" />
          </template>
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
      </div>
    </div>

    <!-- 新建目录弹窗 -->
    <el-dialog v-model="dirDialog.visible" :title="dirDialog.title" width="420px">
      <el-form label-width="80px" @submit.prevent>
        <el-form-item label="目录名称">
          <el-input v-model="dirForm.name" placeholder="请输入目录名称" maxlength="50" />
        </el-form-item>
        <el-form-item label="父目录">
          <el-select v-model="dirForm.parent_id" placeholder="选择父目录" style="width: 100%">
            <el-option :value="''" label="根目录" />
            <el-option v-for="d in directories" :key="d.directory_id" :value="d.directory_id" :label="d.name" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dirDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="dirDialog.saving" @click="submitDirDialog">确定</el-button>
      </template>
    </el-dialog>

    <!-- 上传文件弹窗 -->
    <el-dialog v-model="uploadDialog.visible" title="上传文件" width="520px">
      <el-form label-width="80px">
        <el-form-item label="目标目录">
          <el-select v-model="uploadTarget" placeholder="选择上传目录" style="width: 100%">
            <el-option :value="''" label="根目录" />
            <el-option v-for="d in directories" :key="d.directory_id" :value="d.directory_id" :label="d.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="选择文件">
          <el-upload
            ref="uploadRef"
            v-model:file-list="uploadFileList"
            drag
            multiple
            :accept="'.docx,.pdf,.png,.jpg,.jpeg,.gif,.webp,.bmp'"
            :auto-upload="false"
            class="upload-drag"
          >
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">将文件拖到此处，或<em>点击选择文件</em></div>
            <div class="upload-hint">支持 docx / pdf / 图片，可多选</div>
          </el-upload>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="uploadDialog.uploading" @click="submitUpload">开始上传</el-button>
      </template>
    </el-dialog>

    <!-- 目录右键菜单 -->
    <div
      v-if="ctxMenu.visible"
      class="dir-ctx-menu"
      :style="{ left: ctxMenu.x + 'px', top: ctxMenu.y + 'px' }"
      @click.stop
    >
      <div class="dir-ctx-item" @click="renameDir(ctxMenu.node)">重命名</div>
      <div class="dir-ctx-item danger" @click="removeDir(ctxMenu.node)">删除</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { UploadFiles, UploadRawFile } from 'element-plus'
import type { Component } from 'vue'
import {
  Search, Refresh, Delete, Document, Picture, UploadFilled,
  Folder, FolderAdd, Fold, Expand,
} from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { usePagination } from '@/composables/usePagination'
import { listDirectories, createDirectory, updateDirectory, deleteDirectory } from '@/api/directory'
import { listFiles, uploadFile, batchUploadFiles, deleteFiles, downloadFile } from '@/api/file'
import { formatBytes, formatDateTime } from '@/utils/format'
import type { DirectoryResp, FileListResp } from '@/types/file'
import type { FileType } from '@/types/common'

const router = useRouter()

/* ---------- 目录树 ---------- */
interface DirTreeNode {
  directory_id: string
  name: string
  parent_id: string | null
  children: DirTreeNode[]
}

const directories = ref<DirectoryResp[]>([])
const dirLoading = ref(false)
/** 当前选中目录，'' 表示根目录（全部文件） */
const currentDirId = ref('')
const dirCollapsed = ref(false)

async function loadDirectories() {
  dirLoading.value = true
  try {
    const res = await listDirectories(1, 100)
    directories.value = res.items
  } catch (e) {
    /* 错误已由 http 拦截器提示 */
  } finally {
    dirLoading.value = false
  }
}

/** 平铺目录列表 → 树（根节点 parent_id 为 null/空） */
function buildTree(list: DirectoryResp[]): DirTreeNode[] {
  const map = new Map<string, DirTreeNode>()
  list.forEach((d) => {
    map.set(d.directory_id, { directory_id: d.directory_id, name: d.name, parent_id: d.parent_id, children: [] })
  })
  const roots: DirTreeNode[] = []
  map.forEach((node) => {
    const parent = node.parent_id ? map.get(node.parent_id) : undefined
    if (parent) parent.children.push(node)
    else roots.push(node)
  })
  return roots
}

const treeData = computed<DirTreeNode[]>(() => {
  const roots = buildTree(directories.value)
  return [{ directory_id: '', name: '全部文件', parent_id: null, children: roots }]
})

function onNodeClick(data: DirTreeNode) {
  currentDirId.value = data.directory_id
  resetAndLoad()
}

/* ---------- 目录右键菜单 ---------- */
interface CtxMenuState {
  visible: boolean
  x: number
  y: number
  node: DirTreeNode | null
}
const ctxMenu = reactive<CtxMenuState>({ visible: false, x: 0, y: 0, node: null })

function onNodeContextMenu(event: MouseEvent, data: DirTreeNode) {
  if (!data.directory_id) return // 根节点不可操作
  ctxMenu.visible = true
  ctxMenu.x = event.clientX
  ctxMenu.y = event.clientY
  ctxMenu.node = data
}

function hideCtxMenu() {
  ctxMenu.visible = false
  ctxMenu.node = null
}

function onDocClick() {
  hideCtxMenu()
}
onMounted(() => document.addEventListener('click', onDocClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick))

/* ---------- 新建 / 重命名 / 删除目录 ---------- */
const dirDialog = reactive<{ visible: boolean; title: string; saving: boolean; mode: 'create' | 'rename'; directoryId: string }>({
  visible: false,
  title: '新建目录',
  saving: false,
  mode: 'create',
  directoryId: '',
})
const dirForm = reactive<{ name: string; parent_id: string }>({ name: '', parent_id: '' })

function openDirDialog() {
  dirDialog.mode = 'create'
  dirDialog.title = '新建目录'
  dirForm.name = ''
  dirForm.parent_id = currentDirId.value || ''
  dirDialog.visible = true
}

async function submitDirDialog() {
  const name = dirForm.name.trim()
  if (!name) {
    ElMessage.warning('请输入目录名称')
    return
  }
  dirDialog.saving = true
  try {
    if (dirDialog.mode === 'create') {
      await createDirectory({ name, parent_id: dirForm.parent_id || null })
      ElMessage.success('目录创建成功')
    } else {
      await updateDirectory(dirDialog.directoryId, { name })
      ElMessage.success('目录已重命名')
    }
    dirDialog.visible = false
    await loadDirectories()
  } catch (e) {
    /* 已提示 */
  } finally {
    dirDialog.saving = false
  }
}

async function renameDir(node: DirTreeNode | null) {
  hideCtxMenu()
  if (!node?.directory_id) return
  try {
    const { value } = await ElMessageBox.prompt('请输入新的目录名称', '重命名目录', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      inputValue: node.name,
      inputPattern: /\S+/,
      inputErrorMessage: '名称不能为空',
    })
    await updateDirectory(node.directory_id, { name: value.trim() })
    ElMessage.success('目录已重命名')
    await loadDirectories()
  } catch (e) {
    /* 取消或失败，错误已提示 */
  }
}

async function removeDir(node: DirTreeNode | null) {
  hideCtxMenu()
  if (!node?.directory_id) return
  try {
    await ElMessageBox.confirm(`确定删除目录「${node.name}」吗？删除后该目录下的文件将不再展示。`, '删除目录', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch (e) {
    return // 用户取消
  }
  try {
    await deleteDirectory(node.directory_id)
    ElMessage.success('目录已删除')
    if (currentDirId.value === node.directory_id) currentDirId.value = ''
    await loadDirectories()
    await loadFiles()
  } catch (e) {
    /* 已提示 */
  }
}

/* ---------- 文件列表 ---------- */
const files = ref<FileListResp[]>([])
const keyword = ref('')
const typeFilter = ref('')
const selectedRows = ref<FileListResp[]>([])
const deleting = ref(false)
const downloadingId = ref('')
const { page, pageSize, total, loading, onPageChange, onSizeChange } = usePagination(20)

const TYPE_META: Record<FileType, { icon: Component; color: string; label: string }> = {
  docx: { icon: Document, color: '#409eff', label: 'Word 文档' },
  pdf: { icon: Document, color: '#f56c6c', label: 'PDF 文档' },
  image: { icon: Picture, color: '#67c23a', label: '图片' },
}

const typeOptions = [
  { value: 'docx', label: 'Word 文档' },
  { value: 'pdf', label: 'PDF 文档' },
  { value: 'image', label: '图片' },
]

async function loadFiles() {
  loading.value = true
  try {
    const res = await listFiles({
      page: page.value,
      page_size: pageSize.value,
      directory_id: currentDirId.value || null,
      keyword: keyword.value.trim() || null,
      file_type: typeFilter.value || null,
    })
    files.value = res.items
    total.value = res.total
  } catch (e) {
    /* 已提示 */
  } finally {
    loading.value = false
  }
}

function resetAndLoad() {
  onPageChange(1)
  loadFiles()
}

function handleSearch() {
  resetAndLoad()
}

function handleReset() {
  keyword.value = ''
  typeFilter.value = ''
  currentDirId.value = ''
  resetAndLoad()
}

function handlePageChange(p: number) {
  onPageChange(p)
  loadFiles()
}

function handleSizeChange(size: number) {
  onSizeChange(size)
  loadFiles()
}

function onSelectionChange(rows: FileListResp[]) {
  selectedRows.value = rows
}

function goDetail(row: FileListResp) {
  router.push(`/files/${row.file_id}`)
}

async function handleDownload(row: FileListResp) {
  downloadingId.value = row.file_id
  try {
    await downloadFile(row.file_id)
  } catch (e) {
    /* 已提示 */
  } finally {
    downloadingId.value = ''
  }
}

async function handleBatchDelete() {
  if (!selectedRows.value.length) return
  try {
    await ElMessageBox.confirm(`确定删除选中的 ${selectedRows.value.length} 个文件吗？删除后不可恢复。`, '批量删除', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch (e) {
    return // 用户取消
  }
  deleting.value = true
  try {
    await deleteFiles(selectedRows.value.map((r) => r.file_id))
    ElMessage.success('删除成功')
    selectedRows.value = []
    await loadFiles()
  } catch (e) {
    /* 已提示 */
  } finally {
    deleting.value = false
  }
}

/* ---------- 上传 ---------- */
const uploadDialog = reactive<{ visible: boolean; uploading: boolean }>({ visible: false, uploading: false })
const uploadTarget = ref('')
const uploadFileList = ref<UploadFiles>([])

function openUploadDialog() {
  uploadTarget.value = currentDirId.value || ''
  uploadFileList.value = []
  uploadDialog.visible = true
}

async function submitUpload() {
  const raws = uploadFileList.value.map((f) => f.raw).filter((raw): raw is UploadRawFile => !!raw)
  if (!raws.length) {
    ElMessage.warning('请先选择要上传的文件')
    return
  }
  uploadDialog.uploading = true
  try {
    const dirId = uploadTarget.value || null
    if (raws.length === 1) {
      await uploadFile(raws[0], dirId)
      ElMessage.success('文件上传成功')
    } else {
      await batchUploadFiles(raws, dirId)
      ElMessage.success(`成功上传 ${raws.length} 个文件`)
    }
    uploadDialog.visible = false
    uploadFileList.value = []
    await loadFiles()
  } catch (e) {
    /* 已提示 */
  } finally {
    uploadDialog.uploading = false
  }
}

onMounted(() => {
  loadDirectories()
  loadFiles()
})
</script>

<style scoped>
.file-layout {
  display: flex;
  align-items: flex-start;
  gap: 16px;
}

.dir-panel {
  width: 260px;
  flex-shrink: 0;
  padding: 12px;
  transition: width 0.25s ease;
  overflow: hidden;
}

.dir-panel.dir-collapsed {
  width: 52px;
  padding: 12px 8px;
}

.dir-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  white-space: nowrap;
}

.dir-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  color: #303133;
}

.dir-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}

.dir-body {
  max-height: calc(100vh - 240px);
  overflow-y: auto;
  font-size: 13px;
}

.table-panel {
  flex: 1;
  min-width: 0;
}

.toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.toolbar-spacer {
  flex: 1;
}

.file-name-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  color: #303133;
}

.file-name-cell:hover .file-name {
  color: #409eff;
}

.file-type-icon {
  font-size: 18px;
  flex-shrink: 0;
}

.file-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pagination-wrap {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

.upload-drag {
  width: 100%;
}

.upload-hint {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}

/* 目录右键菜单 */
.dir-ctx-menu {
  position: fixed;
  z-index: 3000;
  min-width: 110px;
  background: #fff;
  border-radius: 6px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.12);
  padding: 4px 0;
}

.dir-ctx-item {
  padding: 8px 14px;
  font-size: 13px;
  cursor: pointer;
  color: #303133;
}

.dir-ctx-item:hover {
  background: #f5f7fa;
}

.dir-ctx-item.danger {
  color: #f56c6c;
}
</style>