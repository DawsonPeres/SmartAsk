<template>
  <el-menu
    :default-active="activeMenu"
    :collapse="appStore.sidebarCollapsed"
    :background-color="sidebarBg"
    :text-color="sidebarText"
    :active-text-color="sidebarActiveText"
    router
    class="app-sidebar"
  >
    <div class="sidebar-logo">
      <el-icon :size="26" :color="logoColor"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8.5 6h7M6 8.5v7M18 8.5v7M8.5 18h7"/></svg></el-icon>
      <span v-show="!appStore.sidebarCollapsed" class="logo-text">SmartAsk</span>
    </div>
    <el-menu-item index="/dashboard">
      <el-icon><DataBoard /></el-icon>
      <template #title>工作台</template>
    </el-menu-item>
    <el-menu-item index="/files">
      <el-icon><Folder /></el-icon>
      <template #title>文件库</template>
    </el-menu-item>
    <el-menu-item index="/schema">
      <el-icon><Setting /></el-icon>
      <template #title>Schema 配置</template>
    </el-menu-item>
    <el-menu-item index="/rules">
      <el-icon><Document /></el-icon>
      <template #title>规则配置</template>
    </el-menu-item>
    <el-menu-item index="/process">
      <el-icon><Timer /></el-icon>
      <template #title>处理任务</template>
    </el-menu-item>
    <el-menu-item index="/cut">
      <el-icon><Scissor /></el-icon>
      <template #title>切分审核</template>
    </el-menu-item>
    <el-menu-item index="/extraction">
      <el-icon><MagicStick /></el-icon>
      <template #title>抽取审核</template>
    </el-menu-item>
    <el-menu-item index="/graph">
      <el-icon><Share /></el-icon>
      <template #title>知识图谱</template>
    </el-menu-item>
    <el-menu-item index="/export">
      <el-icon><Download /></el-icon>
      <template #title>数据导出</template>
    </el-menu-item>
    <el-menu-item index="/chat">
      <el-icon><ChatDotRound /></el-icon>
      <template #title>智能问答</template>
    </el-menu-item>
  </el-menu>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAppStore } from '@/stores/app'
import {
  DataBoard, Folder, Scissor, MagicStick, Share, Setting, Document, Download, ChatDotRound, Timer,
} from '@element-plus/icons-vue'

const route = useRoute()
const appStore = useAppStore()

// DESIGN 深色侧边栏 token
const sidebarBg = '#17181c'
const sidebarText = '#858585'
const sidebarActiveText = '#ffffff'
const logoColor = '#4176e6'

// 高亮当前一级菜单：/files/xxx → /files
const activeMenu = computed(() => {
  const path = route.path
  const top = path.split('/')[1]
  return top ? `/${top}` : '/dashboard'
})
</script>

<style scoped>
.app-sidebar {
  border-right: none;
  height: 100%;
}
.sidebar-logo {
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: #fff;
  font-weight: 600;
  font-size: 16px;
  background: #16222e;
}
.logo-text {
  white-space: nowrap;
}
</style>
