<template>
  <div class="chat-input">
    <el-input
      v-model="text"
      type="textarea"
      :rows="2"
      placeholder="请输入问题，如：车辆制动系统故障如何处理？"
      :disabled="disabled"
      @keydown.enter.exact.prevent="submit"
      @keydown.enter.shift.exact="() => {}"
    />
    <div class="input-actions">
      <span class="hint">Enter 发送，Shift+Enter 换行</span>
      <div class="btn-group">
        <el-button v-if="streaming" size="small" @click="onStop">
          <el-icon><VideoPause /></el-icon> 停止
        </el-button>
        <el-button type="primary" size="small" :loading="thinking" :disabled="disabled || !text.trim()" @click="submit">
          发送
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { VideoPause } from '@element-plus/icons-vue'

const props = defineProps<{
  disabled?: boolean
  streaming?: boolean
  thinking?: boolean
}>()
const emit = defineEmits<{
  (e: 'send', content: string): void
  (e: 'stop'): void
}>()

const text = ref('')

function submit() {
  const content = text.value.trim()
  if (!content || props.disabled) return
  emit('send', content)
  text.value = ''
}

function onStop() {
  emit('stop')
}
</script>

<style scoped>
.chat-input {
  border-top: 1px solid #e4e7ed;
  padding: 12px 16px;
  background: #fff;
}
.input-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 8px;
}
.hint {
  font-size: 12px;
  color: #909399;
}
.btn-group { display: flex; gap: 8px; }
</style>
