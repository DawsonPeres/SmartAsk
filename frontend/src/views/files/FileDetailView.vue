<!-- eslint-disable -->
<template>
  <div class="page-container">
    <PageHeader title="文件详情">
      <el-button :icon="Back" @click="goBack">返回文件库</el-button>
    </PageHeader>

    <div class="page-card detail-card" v-loading="loading">
      <template v-if="fileInfo">
        <!-- 文件头部 -->
        <div class="file-head">
          <el-icon class="file-head-icon" :style="{ color: typeMeta.color }">
            <component :is="typeMeta.icon" />
          </el-icon>
          <div class="file-head-info">
            <div class="file-title">{{ fileInfo.file_name }}</div>
            <div class="text-secondary file-sub">{{ typeMeta.label }} · {{ formatBytes(fileInfo.file_size) }}</div>
          </div>
          <StatusTag kind="file" :value="fileInfo.status" />
        </div>

        <!-- 详细信息 -->
        <el-descriptions :column="2" border class="mt-16">
          <el-descriptions-item label="文件名称">{{ fileInfo.file_name }}</el-descriptions-item>
          <el-descriptions-item label="文件类型">{{ typeMeta.label }}</el-descriptions-item>
          <el-descriptions-item label="文件大小">{{ formatBytes(fileInfo.file_size) }}</el-descriptions-item>
          <el-descriptions-item label="处理状态">
            <StatusTag kind="file" :value="fileInfo.status" />
          </el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatDateTime(fileInfo.create_at) }}</el-descriptions-item>
          <el-descriptions-item label="文件路径">{{ fileInfo.file_path || '-' }}</el-descriptions-item>
        </el-descriptions>

        <!-- 操作入口 -->
        <div class="action-card mt-16">
          <h4 class="action-title">操作入口</h4>
          <div class="action-buttons">
            <el-button type="primary" :icon="Timer" @click="goProcess">处理任务</el-button>
            <el-button type="primary" :icon="Scissor" @click="goCut">切分审核</el-button>
            <el-button type="primary" :icon="MagicStick" @click="goExtraction">抽取审核</el-button>
            <el-button :icon="Download" :loading="downloading" @click="handleDownload">下载文件</el-button>
          </div>
        </div>
      </template>
      <EmptyState v-else-if="!loading" description="未找到该文件" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Back, Download, Scissor, MagicStick, Document, Picture, Timer } from '@element-plus/icons-vue'
import type { Component } from 'vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { getFile, downloadFile } from '@/api/file'
import { formatBytes, formatDateTime } from '@/utils/format'
import type { FileDetailResp } from '@/types/file'

const route = useRoute()
const router = useRouter()

const fileId = computed(() => String(route.params.id || ''))
const fileInfo = ref<FileDetailResp | null>(null)
const loading = ref(false)
const downloading = ref(false)

const TYPE_META: Record<string, { icon: Component; color: string; label: string }> = {
  docx: { icon: Document, color: '#409eff', label: 'Word 文档' },
  pdf: { icon: Document, color: '#f56c6c', label: 'PDF 文档' },
  image: { icon: Picture, color: '#67c23a', label: '图片' },
}

const typeMeta = computed(() => {
  const t = fileInfo.value?.file_type || ''
  return TYPE_META[t] || { icon: Document, color: '#909399', label: t || '未知类型' }
})

async function load() {
  if (!fileId.value) return
  loading.value = true
  try {
    fileInfo.value = await getFile(fileId.value)
  } catch (e) {
    /* 已提示 */
  } finally {
    loading.value = false
  }
}

async function handleDownload() {
  downloading.value = true
  try {
    await downloadFile(fileId.value)
  } catch (e) {
    /* 已提示 */
  } finally {
    downloading.value = false
  }
}

function goProcess() {
  router.push(`/process?file_id=${fileId.value}`)
}

function goCut() {
  router.push(`/cut?doc_id=${fileId.value}`)
}

function goExtraction() {
  router.push(`/extraction?doc_id=${fileId.value}`)
}

function goBack() {
  router.push('/files')
}

onMounted(load)
</script>

<style scoped>
.detail-card {
  max-width: 960px;
}

.file-head {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 8px 4px 16px;
  border-bottom: 1px solid #ebeef5;
}

.file-head-icon {
  font-size: 34px;
  flex-shrink: 0;
}

.file-head-info {
  flex: 1;
  min-width: 0;
}

.file-title {
  font-size: 18px;
  font-weight: 600;
  color: #303133;
  word-break: break-all;
}

.file-sub {
  margin-top: 4px;
  font-size: 13px;
}

.action-card {
  border: 1px dashed #dcdfe6;
  border-radius: 8px;
  padding: 16px;
  background: #fafafa;
}

.action-title {
  margin: 0 0 12px;
  font-size: 15px;
  font-weight: 600;
  color: #303133;
}

.action-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
</style>