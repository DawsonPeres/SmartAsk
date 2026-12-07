/** WebSocket 问答协议：与 app/schemas/chat.py 及 core/constants.py 对齐 */

export const WS_CLIENT_TYPES = ['chat_send', 'chat_stop', 'intent_confirm', 'entity_confirm'] as const
export type WsClientType = typeof WS_CLIENT_TYPES[number]

export const WS_SERVER_TYPES = [
  'connect_success',
  'intent_recognition_status',
  'entity_alignment_status',
  'knowledge_acquire_status',
  'doc_extract_status',
  'summary_output_status',
  'thinking_finished',
  'answer_stream',
  'wait_answer',
  'skip_output',
  'error',
  'finished',
] as const
export type WsServerType = typeof WS_SERVER_TYPES[number]

export interface WsEnvelope<T = unknown> {
  type: WsServerType | WsClientType
  request_id?: string | null
  connection_id?: string | null
  timestamp?: number | null
  data: T | null
}

export interface ChatSendReq {
  content: string
  knowledge_id?: string | null
  intent_code?: string | null
}

export interface IntentConfirmReq {
  intent_code: string
  supplement?: string | null
  intent_problems?: string[]
}

export interface EntityConfirmReq {
  entity: string
  supplement?: string | null
}

export interface AnswerStreamData {
  sequence: number
  content: string
  is_last: boolean
}

export interface StageStatusData {
  status: string
  detail?: string | null
  intent_list?: string[]
  entity_list?: string[]
  log?: string | null
  message?: string | null
  split_problem?: string | null
}

export interface WaitAnswerData extends StageStatusData {}

export interface ErrorData {
  message?: string | null
  code?: number | string | null
  status?: string | null
  detail?: string | null
  log?: string | null
}

/** 问答阶段步骤（与 QaStage 对应） */
export const QA_STAGES = [
  { key: 'intent_recognition', label: '意图识别', color: '#409EFF' },
  { key: 'entity_alignment', label: '实体对齐', color: '#67C23A' },
  { key: 'knowledge_acquire', label: '知识获取', color: '#E6A23C' },
  { key: 'doc_extract', label: '文档提取', color: '#9c27b0' },
  { key: 'summary_output', label: '汇总输出', color: '#F56C6C' },
] as const
