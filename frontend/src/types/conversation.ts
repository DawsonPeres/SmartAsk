/** 会话类型：与 app/schemas/conversation.py 对齐 */

export interface ConversationResp {
  conversation_id: string
  title: string
  summary_status: number | boolean
  last_message_time?: string | null
  message_count: number
  conversation_summary?: string | null
  create_time?: string | null
}

export interface ConversationCreateReq {
  knowledge_id?: string | null
  first_message?: string | null
  default_kb_code?: string | null
}

export interface ConversationListResp {
  today: ConversationResp[]
  last_7_days: ConversationResp[]
  last_30_days: ConversationResp[]
  earlier: ConversationResp[]
  total?: number
}

export interface GraphTraceabilityItem {
  source_entity: string
  relation: string
  target_entity: string
  evidence?: string | null
}

export interface FileTraceabilityItem {
  file_id: string
  file_name: string
  segments: string[]
}

export interface MessageResp {
  message_id: string
  conversation_id?: string
  role: 'user' | 'assistant' | 'system' | string
  content: string
  status: number | string
  create_time: string
  knowledge_id?: number | string | null
  knowledge_name?: string | null
  graph_traceability?: GraphTraceabilityItem[]
  files_traceability?: FileTraceabilityItem[]
  error_msg?: string | null
}

export interface ConversationDetail {
  conversation_id: string
  items: MessageResp[]
  total: number
}

export interface IntentResp {
  intent_code: string
  intent_name: string
}
