/** 会话接口：/microapp/api/conversation 系列（无认证，user_id 不传=0） */
import { get, post, del } from './http'
import type {
  ConversationCreateReq,
  ConversationDetail,
  ConversationListResp,
  ConversationResp,
} from '@/types/conversation'

export function createConversation(data: ConversationCreateReq) {
  return post<ConversationResp>('/microapp/api/conversation', data)
}

export function listConversations() {
  return get<ConversationListResp>('/microapp/api/conversation')
}

export function getConversation(conversationId: string) {
  return get<ConversationDetail>(`/microapp/api/conversation/${conversationId}`)
}

export function deleteConversation(conversationId: string) {
  return del<{ deleted: boolean; conversation_id: string }>(`/microapp/api/conversation/${conversationId}`)
}
