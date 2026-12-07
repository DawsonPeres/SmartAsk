<template>
  <div class="app-layout">
    <aside class="app-aside" :class="{ collapsed: appStore.sidebarCollapsed }">
      <AppSidebar />
    </aside>
    <div class="app-main">
      <AppHeader />
      <main class="app-content">
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import AppSidebar from './AppSidebar.vue'
import AppHeader from './AppHeader.vue'
import { useAppStore } from '@/stores/app'

const appStore = useAppStore()
</script>

<style scoped>
.app-layout {
  display: flex;
  height: 100vh;
  overflow: hidden;
}
.app-aside {
  width: 220px;
  transition: width 0.2s;
  background: #1d2b3a;
  flex-shrink: 0;
}
.app-aside.collapsed {
  width: 64px;
}
.app-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.app-content {
  flex: 1;
  overflow: auto;
  padding: 0;
}
</style>
