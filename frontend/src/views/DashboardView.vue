<template>
  <div class="page-container">
    <PageHeader title="工作台" />

    <!-- 统计卡片 -->
    <el-row :gutter="16" class="stat-row">
      <el-col :span="6" v-for="card in statCards" :key="card.key">
        <div class="stat-card">
          <div class="stat-icon" :style="{ background: card.color }">
            <el-icon :size="24" color="#fff"><component :is="card.icon" /></el-icon>
          </div>
          <div class="stat-info">
            <div class="stat-value">{{ card.value }}</div>
            <div class="stat-label">{{ card.label }}</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <el-row :gutter="16" class="mt-16">
      <el-col :span="12">
        <div class="page-card">
          <div class="flex-between mb-16">
            <h3 class="section-title">快捷入口</h3>
          </div>
          <div class="quick-grid">
            <div v-for="entry in quickEntries" :key="entry.path" class="quick-item" @click="router.push(entry.path)">
              <el-icon :size="22" :color="entry.color"><component :is="entry.icon" /></el-icon>
              <span>{{ entry.label }}</span>
            </div>
          </div>
        </div>
      </el-col>
      <el-col :span="12">
        <div class="page-card">
          <div class="flex-between mb-16">
            <h3 class="section-title">最近会话</h3>
            <el-button link type="primary" size="small" @click="router.push('/chat')">全部</el-button>
          </div>
          <div v-if="recentConversations.length" class="recent-list">
            <div v-for="c in recentConversations" :key="c.conversation_id" class="recent-item" @click="router.push('/chat')">
              <div class="recent-title">{{ c.title || '新会话' }}</div>
              <div class="recent-meta">{{ c.message_count }} 条 · {{ formatRelativeTime(c.last_message_time) }}</div>
            </div>
          </div>
          <el-empty v-else description="暂无会话" :image-size="60" />
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import {
  Folder, Scissor, MagicStick, Share, ChatDotRound, Document, Download, Setting,
} from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { listFiles } from '@/api/file'
import { listConversations } from '@/api/conversation'
import { formatRelativeTime } from '@/utils/format'
import type { ConversationResp } from '@/types/conversation'

const router = useRouter()
const statCards = ref([
  { key: 'files', label: '文件总数', value: '-', icon: Folder, color: '#409eff' },
  { key: 'conversations', label: '会话总数', value: '-', icon: ChatDotRound, color: '#67c23a' },
  { key: 'pending', label: '待审核', value: '-', icon: MagicStick, color: '#e6a23c' },
  { key: 'done', label: '已完成', value: '-', icon: Share, color: '#9c27b0' },
])
const quickEntries = [
  { path: '/files', label: '文件库', icon: Folder, color: '#409eff' },
  { path: '/cut', label: '切分审核', icon: Scissor, color: '#67c23a' },
  { path: '/extraction', label: '抽取审核', icon: MagicStick, color: '#e6a23c' },
  { path: '/graph', label: '知识图谱', icon: Share, color: '#9c27b0' },
  { path: '/chat', label: '智能问答', icon: ChatDotRound, color: '#f56c6c' },
  { path: '/rules', label: '规则配置', icon: Document, color: '#00b4d8' },
  { path: '/export', label: '数据导出', icon: Download, color: '#20c997' },
  { path: '/schema', label: 'Schema 管理', icon: Setting, color: '#ff6b6b' },
]
const recentConversations = ref<ConversationResp[]>([])

async function loadStats() {
  try {
    const files = await listFiles({ page: 1, page_size: 1 })
    statCards.value[0].value = String(files.total)
  } catch (e) { /* 后端不可用时保持 - */ }
  try {
    const convs = await listConversations()
    const all = [...(convs.today || []), ...(convs.last_7_days || []), ...(convs.last_30_days || []), ...(convs.earlier || [])]
    statCards.value[1].value = String(all.length)
    recentConversations.value = all.slice(0, 5)
  } catch (e) { /* 忽略 */ }
}

onMounted(() => {
  loadStats()
})
</script>

<style scoped>
.stat-row { margin-bottom: 4px; }
.stat-card {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  display: flex;
  align-items: center;
  gap: 16px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.stat-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.stat-value {
  font-size: 24px;
  font-weight: 700;
  color: #303133;
}
.stat-label {
  font-size: 13px;
  color: #909399;
}
.section-title { margin: 0; font-size: 16px; color: #303133; }
.quick-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}
.quick-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 16px;
  border: 1px solid #e4e7ed;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s;
  font-size: 13px;
  color: #606266;
}
.quick-item:hover {
  border-color: #409eff;
  color: #409eff;
  box-shadow: 0 2px 8px rgba(64,158,255,0.15);
}
.recent-list .recent-item {
  padding: 10px 12px;
  border-radius: 6px;
  cursor: pointer;
}
.recent-item:hover { background: #f5f7fa; }
.recent-title {
  font-size: 14px;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.recent-meta {
  font-size: 12px;
  color: #909399;
  margin-top: 2px;
}
</style>
