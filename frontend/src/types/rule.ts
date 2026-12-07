/** 抽取规则类型：与 app/schemas/rule.py 对齐 */

export interface RuleTemplateResp {
  template_code: string
  template_name: string
  rule_category?: 'extract' | 'cut'
  description?: string | null
  status: number
  version: number
  create_at?: string | null
  update_at?: string | null
}

export interface RuleTemplateCreateReq {
  template_code: string
  template_name: string
  rule_category?: 'extract' | 'cut'
  description?: string | null
}

export interface RuleTemplateUpdateReq {
  template_name?: string | null
  rule_category?: 'extract' | 'cut' | null
  description?: string | null
  status?: number | null
}

export interface RuleItemResp {
  id: number
  template_code: string
  link_code?: string | null
  link_name?: string | null
  entity_type: string
  entity_type_code?: string | null
  attr_name?: string | null
  rule_text?: string | null
  new_rule_text?: string | null
  supplement_rule?: string | null
  process_mode?: string | null
  rule_type?: string | null
  sample_text?: string | null
  sort_order: number
  status: number
  create_at?: string | null
  update_at?: string | null
}

export interface RuleItemCreateReq {
  template_code: string
  link_code?: string | null
  link_name?: string | null
  entity_type: string
  entity_type_code?: string | null
  attr_name?: string | null
  rule_text?: string | null
  new_rule_text?: string | null
  supplement_rule?: string | null
  process_mode?: string | null
  rule_type?: string | null
  sample_text?: string | null
  sort_order?: number
}

export interface RuleItemUpdateReq {
  link_code?: string | null
  link_name?: string | null
  entity_type?: string | null
  entity_type_code?: string | null
  attr_name?: string | null
  rule_text?: string | null
  new_rule_text?: string | null
  supplement_rule?: string | null
  process_mode?: string | null
  rule_type?: string | null
  sample_text?: string | null
  sort_order?: number | null
  status?: number | null
}

export interface RuleTemplateDetail {
  template: RuleTemplateResp
  items: RuleItemResp[]
}

export interface RuleImportResp {
  template_code: string
  imported_count: number
  skipped_count: number
}
