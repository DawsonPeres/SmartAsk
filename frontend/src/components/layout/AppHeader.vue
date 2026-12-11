<template>
  <div class="app-header">
    <div class="header-left">
      <el-icon class="collapse-btn" :size="20" @click="appStore.toggleSidebar()">
        <Expand v-if="appStore.sidebarCollapsed" />
        <Fold v-else />
      </el-icon>
      <span class="header-title">{{ pageTitle }}</span>
    </div>
    <div class="header-right">
      <el-tag size="small" type="info">智能问答与知识图谱平台</el-tag>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { Expand, Fold } from '@element-plus/icons-vue'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const appStore = useAppStore()
const pageTitle = computed(() => (route.meta.title as string) || 'SmartAsk')
</script>

<style scoped>
.app-header {
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 16px;
  background: var(--dsh-surface);
  border-bottom: 1px solid var(--dsh-hairline);
}
.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.collapse-btn {
  cursor: pointer;
  color: var(--dsh-ink-muted);
}
.collapse-btn:hover {
  color: var(--dsh-primary);
}
.header-title {
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}
</style>
