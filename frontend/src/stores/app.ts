/** 应用 UI 状态：侧栏折叠、当前知识库等 */
import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useAppStore = defineStore('app', () => {
  const sidebarCollapsed = ref(false)
  const currentKnowledgeId = ref<number | null>(null)

  function toggleSidebar() {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  function setKnowledgeId(id: number | null) {
    currentKnowledgeId.value = id
  }

  return { sidebarCollapsed, currentKnowledgeId, toggleSidebar, setKnowledgeId }
})
