<template>
  <div class="page-container">
    <PageHeader title="数据导出">
      <el-button type="primary" :icon="Download" :loading="exporting" @click="doExport">导出</el-button>
      <el-button :icon="Download" :loading="downloading" @click="doDownload">直接下载</el-button>
    </PageHeader>

    <div class="page-card">
      <el-form label-width="100px" style="max-width: 560px">
        <el-form-item label="导出类型">
          <el-radio-group v-model="form.export_type">
            <el-radio value="entities" label="实体">实体</el-radio>
            <el-radio value="relations" label="关系">关系</el-radio>
            <el-radio value="slices" label="切片">切片</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="导出格式">
          <el-radio-group v-model="form.format">
            <el-radio value="csv" label="CSV">CSV</el-radio>
            <el-radio value="json" label="JSON">JSON</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="知识库 ID">
          <el-select v-model="form.knowledge_id" clearable filterable placeholder="选择知识库（导出实体/关系）" style="width: 100%">
            <el-option v-for="kb in knowledgeBases" :key="kb.id" :value="String(kb.id)" :label="kb.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="文件 ID">
          <el-select v-model="form.file_id" clearable filterable placeholder="选择文件（导出切片）" style="width: 100%">
            <el-option v-for="f in files" :key="f.file_id" :value="f.file_id" :label="f.file_name" />
          </el-select>
        </el-form-item>
        <el-form-item label="">
          <div class="hint">
            · 导出实体/关系时选择知识库；导出切片时选择文件。<br/>
            · 「导出」返回下载地址元信息；「直接下载」立即下载文件。
          </div>
        </el-form-item>
      </el-form>

      <!-- 导出结果预览 -->
      <el-divider />
      <div v-if="result" class="result-block">
        <el-alert type="success" :closable="false" title="导出成功">
          <template #default>
            <div>文件名：{{ result.file_name }}</div>
            <div>行数：{{ result.row_count }}</div>
            <div>下载地址：<a :href="result.download_url" target="_blank">{{ result.download_url }}</a></div>
          </template>
        </el-alert>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { Download } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { exportCsv, downloadCsv, type CsvExportReq, type CsvExportResp } from '@/api/csv'
import { listKnowledge } from '@/api/graph'
import { listFiles } from '@/api/file'
import type { KnowledgeBaseItem } from '@/types/graph'
import type { FileListResp } from '@/types/file'

const form = reactive<CsvExportReq>({
  export_type: 'entities',
  format: 'csv',
  knowledge_id: null,
  file_id: null,
})
const knowledgeBases = ref<KnowledgeBaseItem[]>([])
const files = ref<FileListResp[]>([])
const result = ref<CsvExportResp | null>(null)
const exporting = ref(false)
const downloading = ref(false)

async function loadOptions() {
  try {
    const kb = await listKnowledge(1, 100)
    knowledgeBases.value = kb.items
  } catch (e) { /* 忽略 */ }
  try {
    const f = await listFiles({ page: 1, page_size: 100 })
    files.value = f.items
  } catch (e) { /* 忽略 */ }
}

async function doExport() {
  exporting.value = true
  try {
    result.value = await exportCsv({ ...form })
  } catch (e) { /* 已提示 */ } finally {
    exporting.value = false
  }
}

async function doDownload() {
  downloading.value = true
  try {
    await downloadCsv({ ...form })
  } catch (e) { /* 已提示 */ } finally {
    downloading.value = false
  }
}

onMounted(loadOptions)
</script>

<style scoped>
.hint {
  font-size: 12px;
  color: #909399;
  line-height: 1.8;
}
.result-block { margin-top: 8px; }
</style>
