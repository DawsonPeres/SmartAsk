<template>
  <div class="trace-panel">
    <template v-if="filesTraceability?.length">
      <div class="trace-section">
        <div class="trace-title"><el-icon><Document /></el-icon> 文件溯源</div>
        <div v-for="f in filesTraceability" :key="f.file_id" class="trace-file">
          <span class="file-name">{{ f.file_name }}</span>
          <div v-for="(seg, i) in f.segments" :key="i" class="trace-snippet">
            {{ seg }}
          </div>
        </div>
      </div>
    </template>
    <template v-if="graphTraceability?.length">
      <div class="trace-section">
        <div class="trace-title"><el-icon><Share /></el-icon> 图谱溯源</div>
        <div v-for="(g, i) in graphTraceability" :key="i" class="trace-triple">
          <el-tag size="small">{{ g.source_entity }}</el-tag>
          <span class="rel">{{ g.relation }}</span>
          <el-tag size="small" type="success">{{ g.target_entity }}</el-tag>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { Document, Share } from '@element-plus/icons-vue'
import type { FileTraceabilityItem, GraphTraceabilityItem } from '@/types/conversation'

defineProps<{
  filesTraceability?: FileTraceabilityItem[]
  graphTraceability?: GraphTraceabilityItem[]
}>()
</script>

<style scoped>
.trace-panel {
  margin-top: 8px;
  padding: 8px 12px;
  background: #f6f8fc;
  border-radius: 6px;
}
.trace-section { margin-bottom: 6px; }
.trace-section:last-child { margin-bottom: 0; }
.trace-title {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  font-weight: 600;
  color: #606266;
  margin-bottom: 4px;
}
.trace-file {
  font-size: 12px;
  color: #409eff;
  margin: 2px 0;
}
.trace-snippet {
  color: #909399;
  font-size: 12px;
  margin-left: 12px;
}
.trace-triple {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 2px 0;
  font-size: 12px;
}
.rel { color: #e6a23c; }
</style>
