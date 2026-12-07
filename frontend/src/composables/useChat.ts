/** 问答流式逻辑：管理 WS 连接、消息流、阶段状态、中断确认。 */
import { ref, shallowRef, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { ChatSocket } from '@/ws/chatSocket'
import type {
  AnswerStreamData,
  StageStatusData,
  WsEnvelope,
  WsServerType,
} from '@/types/chat'
import type { MessageResp } from '@/types/conversation'

export interface ChatStageState {
  key: string
  label: string
  status: 'idle' | 'running' | 'done' | 'interrupted' | 'error'
  detail: string
}

export interface PendingConfirm {
  kind: 'intent' | 'entity'
  message: string
  intentList: string[]
  entityList: string[]
  problems: string[]
}

const STAGE_KEYS = ['intent_recognition', 'entity_alignment', 'knowledge_acquire', 'doc_extract', 'summary_output']
const STAGE_LABELS: Record<string, string> = {
  intent_recognition: '意图识别',
  entity_alignment: '实体对齐',
  knowledge_acquire: '知识获取',
  doc_extract: '文档提取',
  summary_output: '汇总输出',
}

export function useChat() {
  const socket = shallowRef<ChatSocket | null>(null)
  const messages = ref<MessageResp[]>([])
  const connected = ref(false)
  const streaming = ref(false)
  const streamContent = ref('')
  const currentRequestId = ref('')
  const pendingConfirm = ref<PendingConfirm | null>(null)
  const thinking = ref(false)
  const error = ref<string | null>(null)
  let conversationId = ''

  const stages = ref<ChatStageState[]>(STAGE_KEYS.map((key) => ({
    key,
    label: STAGE_LABELS[key],
    status: 'idle' as const,
    detail: '',
  })))

  const stageLog = ref<string[]>([])

  function setStage(key: string, status: ChatStageState['status'], detail = '') {
    const s = stages.value.find((x) => x.key === key)
    if (s) {
      s.status = status
      s.detail = detail
    }
  }

  function pushLog(line: string) {
    if (line) {
      stageLog.value.push(line)
      if (stageLog.value.length > 200) stageLog.value.shift()
    }
  }

  /** 把服务端阶段状态事件映射到阶段面板 */
  function handleStageStatus(type: WsServerType, data: StageStatusData | null) {
    if (!data) return
    const keyMap: Record<string, string> = {
      intent_recognition_status: 'intent_recognition',
      entity_alignment_status: 'entity_alignment',
      knowledge_acquire_status: 'knowledge_acquire',
      doc_extract_status: 'doc_extract',
      summary_output_status: 'summary_output',
    }
    const key = keyMap[type]
    if (!key) return
    const status = data.status
    if (status === 'running') {
      setStage(key, 'running', data.detail || '')
      thinking.value = true
    } else if (status === 'done' || status === 'confirmed' || status === 'resumed') {
      setStage(key, 'done', data.detail || '')
    } else if (status === 'interrupted' || status === 'waiting') {
      setStage(key, 'interrupted', data.detail || '')
    } else if (status === 'failed') {
      setStage(key, 'error', data.detail || '')
    }
    if (data.log) pushLog(data.log)
    if (data.message) pushLog(data.message)
  }

  /** 建立连接并注册事件 */
  function connect(cid: string) {
    if (!cid) return
    disconnect()
    conversationId = cid
    const sock = new ChatSocket(cid)
    socket.value = sock

    sock.on('connect_success', () => {
      connected.value = true
    })

    sock.on('intent_recognition_status', (env) => handleStageStatus('intent_recognition_status', env.data as StageStatusData | null))
    sock.on('entity_alignment_status', (env) => handleStageStatus('entity_alignment_status', env.data as StageStatusData | null))
    sock.on('knowledge_acquire_status', (env) => handleStageStatus('knowledge_acquire_status', env.data as StageStatusData | null))
    sock.on('doc_extract_status', (env) => handleStageStatus('doc_extract_status', env.data as StageStatusData | null))
    sock.on('summary_output_status', (env) => handleStageStatus('summary_output_status', env.data as StageStatusData | null))

    sock.on('thinking_finished', () => {
      thinking.value = false
    })

    sock.on('answer_stream', (env) => {
      const data = env.data as AnswerStreamData | null
      if (!data) return
      streaming.value = true
      if (data.content) streamContent.value += data.content
      if (data.is_last) {
        finishStream()
      }
    })

    sock.on('wait_answer', (env) => {
      const data = env.data as StageStatusData | null
      const kind = (data?.intent_list?.length || 0) > 0 ? 'intent' : 'entity'
      pendingConfirm.value = {
        kind,
        message: data?.message || '请确认以下信息以继续回答',
        intentList: data?.intent_list || [],
        entityList: data?.entity_list || [],
        problems: [],
      }
      thinking.value = false
      streaming.value = false
    })

    sock.on('skip_output', () => {
      finishStream()
      streaming.value = false
      thinking.value = false
    })

    sock.on('error', (env) => {
      const data = env.data as { message?: string } | null
      error.value = data?.message || '问答过程中出现错误'
      finishStream()
      streaming.value = false
      thinking.value = false
      currentRequestId.value = ''
      ElMessage.error(error.value)
    })

    sock.on('finished', () => {
      finishStream()
      streaming.value = false
      thinking.value = false
      currentRequestId.value = ''
      resetStages()
    })

    sock.connect()
  }

  /** 流结束后把累积内容写入 assistant 消息 */
  function finishStream() {
    if (!streamContent.value) {
      streamContent.value = ''
      return
    }
    const last = messages.value[messages.value.length - 1]
    if (last && last.role === 'assistant' && !last.content) {
      last.content = streamContent.value
      last.status = '1'
    } else {
      messages.value.push({
        message_id: `msg-${Date.now()}`,
        role: 'assistant',
        content: streamContent.value,
        status: '1',
        create_time: new Date().toISOString(),
      } as MessageResp)
    }
    streamContent.value = ''
  }

  function resetStages() {
    stages.value.forEach((s) => {
      s.status = 'idle'
      s.detail = ''
    })
  }

  /** 发送用户消息 */
  function sendMessage(content: string, knowledgeId?: string | null) {
    if (!content.trim() || streaming.value) return
    const requestId = `req-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    currentRequestId.value = requestId
    messages.value.push({
      message_id: `msg-user-${Date.now()}`,
      role: 'user',
      content: content.trim(),
      status: '1',
      create_time: new Date().toISOString(),
    } as MessageResp)
    messages.value.push({
      message_id: `msg-ast-${Date.now()}`,
      role: 'assistant',
      content: '',
      status: '0',
      create_time: new Date().toISOString(),
    } as MessageResp)
    resetStages()
    stageLog.value = []
    streamContent.value = ''
    error.value = null
    streaming.value = true
    thinking.value = true
    socket.value?.send('chat_send', {
      content: content.trim(),
      knowledge_id: knowledgeId || null,
      intent_code: null,
    }, requestId)
  }

  /** 确认意图/实体并恢复 */
  function confirm(payload: { kind: 'intent' | 'entity'; value: string; supplement?: string; problems?: string[] }) {
    if (!socket.value || !currentRequestId.value) return
    if (payload.kind === 'intent') {
      socket.value.send('intent_confirm', {
        intent_code: payload.value,
        supplement: payload.supplement || null,
        intent_problems: payload.problems || [],
      }, currentRequestId.value)
    } else {
      socket.value.send('entity_confirm', {
        entity: payload.value,
        supplement: payload.supplement || null,
      }, currentRequestId.value)
    }
    pendingConfirm.value = null
    thinking.value = true
    streaming.value = true
  }

  /** 停止生成 */
  function stop() {
    socket.value?.send('chat_stop', {})
    streaming.value = false
    thinking.value = false
    finishStream()
    currentRequestId.value = ''
    resetStages()
  }

  /** 断开连接 */
  function disconnect() {
    socket.value?.close()
    socket.value = null
    connected.value = false
    conversationId = ''
  }

  onUnmounted(() => {
    disconnect()
  })

  return {
    messages, connected, streaming, streamContent, thinking, error,
    stages, stageLog, pendingConfirm, currentRequestId,
    connect, disconnect, sendMessage, confirm, stop, finishStream,
  }
}
