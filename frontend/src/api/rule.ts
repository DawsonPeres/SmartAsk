/** 抽取规则接口：/knowledge/extract-rule 系列 */
import { get, post, put, del } from './http'
import type { PageData } from '@/types/common'
import type {
  RuleImportResp,
  RuleItemCreateReq,
  RuleItemResp,
  RuleItemUpdateReq,
  RuleTemplateCreateReq,
  RuleTemplateDetail,
  RuleTemplateResp,
  RuleTemplateUpdateReq,
} from '@/types/rule'

export function listTemplates(page = 1, pageSize = 20, ruleCategory?: 'extract' | 'cut') {
  const params: Record<string, unknown> = { page, page_size: pageSize }
  if (ruleCategory) params.rule_category = ruleCategory
  return get<PageData<RuleTemplateResp>>('/knowledge/extract-rule/templates', params)
}

export function createTemplate(data: RuleTemplateCreateReq) {
  return post<RuleTemplateResp>('/knowledge/extract-rule/templates', data)
}

export function updateTemplate(code: string, data: RuleTemplateUpdateReq) {
  return put<RuleTemplateResp>(`/knowledge/extract-rule/templates/${code}`, data)
}

export function deleteTemplate(code: string) {
  return del<Record<string, unknown>>(`/knowledge/extract-rule/templates/${code}`)
}

export function getTemplateDetail(code: string) {
  return get<RuleTemplateDetail>(`/knowledge/extract-rule/templates/${code}/detail`)
}

export function addRuleItem(data: RuleItemCreateReq) {
  return post<RuleItemResp>(`/knowledge/extract-rule/templates/${data.template_code}/items`, data)
}

export function updateRuleItem(itemId: number, data: RuleItemUpdateReq) {
  return put<RuleItemResp>(`/knowledge/extract-rule/items/${itemId}`, data)
}

export function deleteRuleItem(itemId: number) {
  return del<Record<string, unknown>>(`/knowledge/extract-rule/items/${itemId}`)
}

export function importRuleXlsx(xlsxPath: string, overwrite = true) {
  return post<RuleImportResp>('/knowledge/extract-rule/import-xlsx', { xlsx_path: xlsxPath, overwrite })
}

export function splitPreview(fileId: string, splitRule: string, regex?: string | null, limit = 50) {
  return post<{ segments: { title: string; content_preview: string; length: number }[]; total: number; split_rule: string; has_more: boolean }>('/knowledge/extract-rule/split-preview', {
    file_id: fileId, split_rule: splitRule, regex: regex || null, limit,
  })
}
