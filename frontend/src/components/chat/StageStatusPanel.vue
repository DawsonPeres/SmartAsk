<template>
  <div class="stage-panel">
    <div class="stage-steps">
      <div
        v-for="(s, i) in stages"
        :key="s.key"
        class="stage-item"
        :class="`stage-${s.status}`"
      >
        <div class="stage-dot">
          <el-icon v-if="s.status === 'done'" :size="14"><Check /></el-icon>
          <el-icon v-else-if="s.status === 'running'" :size="14" class="is-loading"><Loading /></el-icon>
          <el-icon v-else-if="s.status === 'error'" :size="14"><Warning /></el-icon>
          <el-icon v-else-if="s.status === 'interrupted'" :size="14"><QuestionFilled /></el-icon>
          <template v-else>{{ i + 1 }}</template>
        </div>
        <span class="stage-label">{{ s.label }}</span>
      </div>
    </div>
    <div v-if="stageLog.length" class="stage-log">
      <div v-for="(line, i) in stageLog" :key="i" class="log-line">{{ line }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Check, Loading, Warning, QuestionFilled } from '@element-plus/icons-vue'
import type { ChatStageState } from '@/composables/useChat'

defineProps<{
  stages: ChatStageState[]
  stageLog: string[]
}>()
</script>

<style scoped>
.stage-panel {
  background: #f8f9fb;
  border: 1px solid #e4e7ed;
  border-radius: 8px;
  padding: 12px 16px;
  margin-bottom: 12px;
}
.stage-steps {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 24px;
}
.stage-item {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #909399;
  font-size: 13px;
}
.stage-dot {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #e4e7ed;
  color: #909399;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
}
.stage-running .stage-dot {
  background: #409eff;
  color: #fff;
}
.stage-running .stage-label {
  color: #409eff;
  font-weight: 600;
}
.stage-done .stage-dot {
  background: #67c23a;
  color: #fff;
}
.stage-done .stage-label {
  color: #67c23a;
}
.stage-error .stage-dot {
  background: #f56c6c;
  color: #fff;
}
.stage-interrupted .stage-dot {
  background: #e6a23c;
  color: #fff;
}
.stage-log {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px dashed #dcdfe6;
  max-height: 120px;
  overflow-y: auto;
}
.log-line {
  font-size: 12px;
  color: #606266;
  line-height: 1.6;
}
</style>
