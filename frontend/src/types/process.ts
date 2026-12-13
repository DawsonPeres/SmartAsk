/** 文件处理任务（切分/抽取双线）类型：与 app/schemas/process.py 对齐 */

export interface ProcessTaskResp {
  task_id: string
  task_type: 'cut' | 'extract'
  task_name?: string | null
  disambiguation?: string | null
  summary?: string | null
  file_id: string
  plan_id?: string | null
  seq?: number | null
  next_task_id?: string | null
  file_name?: string | null
  file_status?: string | null
  link_code?: string | null
  link_name?: string | null
  link_codes?: string[]
  concepts?: string[]
  split_rule?: string | null
  split_template?: string | null
  extract_template?: string | null
  status: 'pending' | 'processing' | 'done' | 'failed' | 'stopped' | 'pending_review' | 'imported' | 'rejected'
  stage?: string | null
  progress?: Record<string, number>
  error_msg?: string | null
  started_at?: string | null
  stopped_at?: string | null
  finished_at?: string | null
  create_at?: string | null
}

export interface ProcessPlanCreateReq {
  file_id: string
  task_name?: string | null
  disambiguation?: string | null
  steps: ('cut' | 'extract')[]
  split_rule?: 'h1' | 'h2' | 'auto'
  split_template?: string | null
  link_code?: string | null
  link_codes?: string[] | null
  extract_template?: string | null
}

export interface ProcessTaskProgressResp {
  task_id: string
  task_type: 'cut' | 'extract'
  task_name?: string | null
  file_id: string
  status: string
  stage?: string | null
  progress?: Record<string, number>
}

export interface ProcessTaskStartCutReq {
  file_id: string
  task_name?: string | null
  split_rule?: 'h1' | 'h2' | 'auto'
  split_template?: string | null
  link_code?: string | null
  link_codes?: string[] | null
}

export interface ProcessTaskStartExtractReq {
  file_id: string
  task_name?: string | null
  disambiguation?: string | null
  link_code?: string | null
  link_codes?: string[] | null
  extract_template: string
}
