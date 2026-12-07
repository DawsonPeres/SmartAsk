/** 意图接口：/microapp/api/intent 系列 */
import { get } from './http'
import type { IntentResp } from '@/types/conversation'

export function listIntents() {
  return get<IntentResp[]>('/microapp/api/intent/list')
}
