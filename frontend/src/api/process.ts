/** 文件处理任务接口：/knowledge/process 系列 */
import { get, post, del, download } from './http'
import type { PageData } from '@/types/common'
import type {
  ProcessPlanCreateReq,
  ProcessTaskProgressResp,
  ProcessTaskResp,
  ProcessTaskStartCutReq,
  ProcessTaskStartExtractReq,
} from '@/types/process'

export function startCutTask(data: ProcessTaskStartCutReq) {
  return post<ProcessTaskResp>('/knowledge/process/tasks/cut', data)
}

export function startExtractTask(data: ProcessTaskStartExtractReq) {
  return post<ProcessTaskResp>('/knowledge/process/tasks/extract', data)
}

export function createProcessPlan(data: ProcessPlanCreateReq) {
  return post<{ plan_id: string; tasks: ProcessTaskResp[] }>('/knowledge/process/plans', data)
}

export function stopTask(taskId: string) {
  return post<ProcessTaskResp>(`/knowledge/process/tasks/${taskId}/stop`)
}

export function listProcessTasks(params: {
  page?: number
  page_size?: number
  task_type?: 'cut' | 'extract' | null
  status?: string | null
} = {}) {
  return get<PageData<ProcessTaskResp>>('/knowledge/process/tasks', params as Record<string, unknown>)
}

export function getProcessTask(taskId: string) {
  return get<ProcessTaskResp>(`/knowledge/process/tasks/${taskId}`)
}

export function getProcessTaskProgress(taskId: string) {
  return get<ProcessTaskProgressResp>(`/knowledge/process/tasks/${taskId}/progress`)
}

export function getProcessTaskLogs(taskId: string) {
  return get<{ logs: { log_id: string; task_id: string; file_id?: string | null; stage?: string | null; level: string; message?: string | null; create_at?: string | null }[] }>(`/knowledge/process/tasks/${taskId}/logs`)
}

export function downloadTaskFile(taskId: string, filename: string) {
  return get(`/knowledge/process/tasks/${taskId}/files/${filename}`)
}

export function deleteProcessTask(taskId: string) {
  return del<{ deleted: boolean; task_id: string }>(`/knowledge/process/tasks/${taskId}`)
}

export function retryProcessTask(taskId: string) {
  return post<ProcessTaskResp>(`/knowledge/process/tasks/${taskId}/retry`)
}

export interface RunningTask extends ProcessTaskResp {
  thread_name?: string | null
}

export function listRunningTasks() {
  return get<{ process: { pid: number; name: string; cmdline: string; memory_mb: number }; running_tasks: RunningTask[] }>('/knowledge/process/tasks/running', undefined, { silent: true })
}
