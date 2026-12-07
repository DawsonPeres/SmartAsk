<template>
  <div class="chat-page">
    <!-- 会话列表 -->
    <aside class="conversation-panel">
      <div class="conv-header">
        <el-button type="primary" size="small" :icon="Plus" @click="createNewConversation">
          新建会话
        </el-button>
      </div>
      <el-scrollbar class="conv-list">
        <div v-for="(group, key) in grouped" :key="key" class="conv-group">
          <div class="group-title">{{ groupLabel[key] }}</div>
          <div
            v-for="c in group"
            :key="c.conversation_id"
            class="conv-item"
            :class="{ active: c.conversation_id === activeConversationId }"
            @click="selectConversation(c)"
          >
            <div class="conv-title">{{ c.title || '新会话' }}</div>
            <div class="conv-meta">
              <span>{{ c.message_count }} 条消息</span>
              <el-icon class="del-icon" @click.stop="removeConversation(c)"><Delete /></el-icon>
            </div>
          </div>
        </div>
        <el-empty v-if="!totalConversations" description="暂无会话" :image-size="60" />
      </el-scrollbar>
    </aside>

    <!-- 聊天主区 -->
    <main class="chat-main">
      <template v-if="activeConversationId">
        <div class="chat-messages" ref="messagesRef">
          <StageStatusPanel
            v-if="chatThinking || chatStreaming || chatPendingConfirm"
            :stages="chatStages"
            :stage-log="chatStageLog"
          />

          <div v-if="chatMessages.length === 0 && !chatStreaming" class="empty-chat">
            <el-empty description="开始你的智能问答吧" :image-size="80" />
          </div>

          <ChatMessage v-for="m in chatMessages" :key="m.message_id" :msg="m" />

          <!-- 中断确认卡片 -->
          <div v-if="pendingConfirm" class="confirm-card">
            <div class="confirm-title">
              <el-icon color="#e6a23c"><QuestionFilled /></el-icon>
              {{ pendingConfirmData.kind === 'intent' ? '请确认意图' : '请确认实体' }}
            </div>
            <div class="confirm-message">{{ pendingConfirmData.message }}</div>
            <div v-if="pendingConfirmData.intentList.length" class="confirm-options">
              <div class="opt-label">候选意图：</div>
              <el-radio-group v-model="confirmValue" size="small">
                <el-radio v-for="intent in pendingConfirmData.intentList" :key="intent" :value="intent" :label="intentLabel(intent)" />
              </el-radio-group>
            </div>
            <div v-else-if="pendingConfirmData.entityList.length" class="confirm-options">
              <div class="opt-label">候选实体：</div>
              <el-radio-group v-model="confirmValue" size="small">
                <el-radio v-for="ent in pendingConfirmData.entityList" :key="ent" :value="ent" :label="ent" />
              </el-radio-group>
            </div>
            <div v-else class="confirm-input">
              <el-input v-model="confirmValue" :placeholder="pendingConfirmData.kind === 'intent' ? '输入意图编码' : '输入实体名称'" size="small" />
            </div>
            <el-input v-model="supplement" placeholder="补充说明（可选）" size="small" class="mt-8" />
            <div class="confirm-actions">
              <el-button size="small" @click="cancelConfirm">取消</el-button>
              <el-button type="primary" size="small" :disabled="!confirmValue" @click="doConfirm">确认并继续</el-button>
            </div>
          </div>
        </div>
        <ChatInput
          :disabled="!chatConnected"
          :streaming="chatStreaming"
          :thinking="chatThinking"
          @send="handleSend"
          @stop="chatStop"
        />
      </template>
      <div v-else class="no-conversation">
        <el-empty description="请选择或新建一个会话开始问答" :image-size="100" />
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Delete, QuestionFilled } from '@element-plus/icons-vue'
import ChatMessage from '@/components/chat/ChatMessage.vue'
import ChatInput from '@/components/chat/ChatInput.vue'
import StageStatusPanel from '@/components/chat/StageStatusPanel.vue'
import { useChat } from '@/composables/useChat'
import {
  createConversation, listConversations, getConversation, deleteConversation,
} from '@/api/conversation'
import { listIntents } from '@/api/intent'
import type { ConversationResp } from '@/types/conversation'

const activeConversationId = ref<string>('')
const conversations = ref<ConversationResp[]>([])
const intents = ref<{ intent_code: string; intent_name: string }[]>([])
const messagesRef = ref<HTMLElement | null>(null)
const confirmValue = ref('')
const supplement = ref('')

const {
  messages: chatMessages,
  connected: chatConnected,
  streaming: chatStreaming,
  streamContent: chatStreamContent,
  thinking: chatThinking,
  error: chatError,
  stages: chatStages,
  stageLog: chatStageLog,
  pendingConfirm: chatPendingConfirm,
  connect: chatConnect,
  disconnect: chatDisconnect,
  sendMessage: chatSendMessage,
  confirm: chatConfirm,
  stop: chatStop,
} = useChat()

const grouped = computed(() => {
  const groups: Record<string, ConversationResp[]> = {
    today: [], last_7_days: [], last_30_days: [], earlier: [],
  }
  conversations.value.forEach((c) => {
    const key = (c as unknown as Record<string, ConversationResp[]>)['_group'] as unknown as string
    // 后端按分组返回；这里用 create_time 简单归类
    if (c.create_time) {
      const days = (Date.now() - new Date(c.create_time).getTime()) / 86400000
      if (days < 1) groups.today.push(c)
      else if (days < 7) groups.last_7_days.push(c)
      else if (days < 30) groups.last_30_days.push(c)
      else groups.earlier.push(c)
    } else {
      groups.earlier.push(c)
    }
  })
  return groups
})
const groupLabel: Record<string, string> = {
  today: '今天',
  last_7_days: '近 7 天',
  last_30_days: '近 30 天',
  earlier: '更早',
}
const totalConversations = computed(() => conversations.value.length)
const pendingConfirm = computed(() => chatPendingConfirm.value)
const pendingConfirmData = computed(() => chatPendingConfirm.value || { kind: 'intent' as const, message: '', intentList: [], entityList: [], problems: [] })

async function loadConversations() {
  try {
    const res = await listConversations()
    conversations.value = [
      ...(res.today || []),
      ...(res.last_7_days || []),
      ...(res.last_30_days || []),
      ...(res.earlier || []),
    ]
    // 标记分组（后端返回分组，前端按 create_time 重新归类）
  } catch (e) {
    // 已提示
  }
}

async function createNewConversation() {
  try {
    const conv = await createConversation({ knowledge_id: null, first_message: null })
    conversations.value.unshift(conv)
    await selectConversation(conv)
  } catch (e) {
    // 已提示
  }
}

async function selectConversation(c: ConversationResp) {
  if (activeConversationId.value === c.conversation_id) return
  chatDisconnect()
  activeConversationId.value = c.conversation_id
  chatMessages.value = []
  await loadMessages(c.conversation_id)
  chatConnect(activeConversationId.value)
}

async function loadMessages(conversationId: string) {
  try {
    const res = await getConversation(conversationId)
    chatMessages.value = res.items || []
    await nextTick()
    scrollToBottom()
  } catch (e) {
    // 已提示
  }
}

async function removeConversation(c: ConversationResp) {
  try {
    await ElMessageBox.confirm(`确定删除会话「${c.title || '新会话'}」吗？`, '删除会话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await deleteConversation(c.conversation_id)
    conversations.value = conversations.value.filter((x) => x.conversation_id !== c.conversation_id)
    if (activeConversationId.value === c.conversation_id) {
      chatDisconnect()
      activeConversationId.value = ''
    }
    ElMessage.success('会话已删除')
  } catch (e) {
    // 取消或失败
  }
}

function handleSend(content: string) {
  chatSendMessage(content, null)
}

function intentLabel(code: string) {
  const found = intents.value.find((i) => i.intent_code === code)
  return found ? `${found.intent_name} (${code})` : code
}

function doConfirm() {
  if (!confirmValue.value) return
  chatConfirm({
    kind: chatPendingConfirm.value?.kind || 'intent',
    value: confirmValue.value,
    supplement: supplement.value || undefined,
  })
  confirmValue.value = ''
  supplement.value = ''
}

function cancelConfirm() {
  chatPendingConfirm.value = null
  confirmValue.value = ''
  supplement.value = ''
}

async function scrollToBottom() {
  await nextTick()
  if (messagesRef.value) {
    messagesRef.value.scrollTop = messagesRef.value.scrollHeight
  }
}

// 监听消息变化自动滚动
watch(() => chatMessages.value.length, () => scrollToBottom())
watch(() => chatStreamContent.value, () => scrollToBottom())

onMounted(async () => {
  await loadConversations()
  try {
    intents.value = await listIntents()
  } catch (e) {
    // 可选
  }
})

onUnmounted(() => {
  chatDisconnect()
})
</script>

<style scoped>
.chat-page {
  display: flex;
  height: calc(100vh - 56px);
  overflow: hidden;
}
.conversation-panel {
  width: 280px;
  background: #fff;
  border-right: 1px solid #e4e7ed;
  display: flex;
  flex-direction: column;
}
.conv-header {
  padding: 12px;
  border-bottom: 1px solid #e4e7ed;
}
.conv-list { flex: 1; }
.conv-group { padding: 8px 12px; }
.group-title {
  font-size: 12px;
  color: #909399;
  margin-bottom: 6px;
}
.conv-item {
  padding: 10px;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.15s;
}
.conv-item:hover { background: #f5f7fa; }
.conv-item.active { background: #ecf5ff; }
.conv-title {
  font-size: 14px;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.conv-meta {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}
.del-icon {
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.15s;
}
.conv-item:hover .del-icon { opacity: 1; }
.del-icon:hover { color: #f56c6c; }

.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: #f8f9fb;
  min-width: 0;
}
.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}
.empty-chat {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
}
.no-conversation {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}

.confirm-card {
  background: #fdf6ec;
  border: 1px solid #faecd8;
  border-radius: 8px;
  padding: 14px 16px;
  margin-bottom: 16px;
}
.confirm-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  color: #e6a23c;
  margin-bottom: 6px;
}
.confirm-message {
  font-size: 13px;
  color: #606266;
  margin-bottom: 8px;
}
.confirm-options { margin-bottom: 8px; }
.opt-label {
  font-size: 12px;
  color: #909399;
  margin-bottom: 4px;
}
.confirm-input { margin-bottom: 8px; }
.confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 10px;
}
</style>