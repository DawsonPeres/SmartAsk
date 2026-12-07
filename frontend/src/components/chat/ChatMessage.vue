<template>
  <div class="chat-msg" :class="`role-${msg.role}`">
    <div class="msg-avatar">
      <el-icon v-if="msg.role === 'user'" :size="18"><User /></el-icon>
      <el-icon v-else :size="18" color="#409eff"><Cpu /></el-icon>
    </div>
    <div class="msg-body">
      <div class="msg-content">
        <template v-if="msg.role === 'assistant' && msg.status === '0' && !msg.content">
          <div class="thinking-placeholder">
            <el-icon class="is-loading"><Loading /></el-icon>
            <span>正在思考…</span>
          </div>
        </template>
        <template v-else-if="msg.role === 'assistant'">
          <div class="markdown-body" v-html="renderedContent"></div>
        </template>
        <template v-else>
          <div class="user-text">{{ msg.content }}</div>
        </template>
        <div v-if="msg.error_msg" class="msg-error">
          <el-icon><WarningFilled /></el-icon> {{ msg.error_msg }}
        </div>
      </div>
      <TraceabilityPanel
        v-if="msg.role === 'assistant' && (msg.files_traceability?.length || msg.graph_traceability?.length)"
        :files-traceability="msg.files_traceability"
        :graph-traceability="msg.graph_traceability"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { User, Cpu, Loading, WarningFilled } from '@element-plus/icons-vue'
import { renderMarkdown } from '@/utils/markdown'
import TraceabilityPanel from './TraceabilityPanel.vue'
import type { MessageResp } from '@/types/conversation'

const props = defineProps<{ msg: MessageResp }>()
const renderedContent = computed(() => renderMarkdown(props.msg.content))
</script>

<style scoped>
.chat-msg {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
}
.msg-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: #e4e7ed;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: #606266;
}
.role-assistant .msg-avatar {
  background: #ecf5ff;
}
.msg-body {
  flex: 1;
  min-width: 0;
}
.msg-content {
  background: #f5f6f8;
  border-radius: 8px;
  padding: 10px 14px;
  display: inline-block;
  max-width: 100%;
  word-break: break-word;
}
.role-user .msg-content {
  background: #ecf5ff;
  color: #1f4e8c;
}
.role-assistant .msg-content {
  background: #f5f6f8;
  color: #303133;
}
.user-text { white-space: pre-wrap; }
.thinking-placeholder {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #909399;
  font-size: 13px;
}
.msg-error {
  margin-top: 6px;
  color: #f56c6c;
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 4px;
}
</style>
