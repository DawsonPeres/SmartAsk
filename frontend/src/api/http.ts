/** axios 封装：统一 {code,data,message} 解包、错误提示、下载。无认证（不携带 token）。 */
import axios, { AxiosError, type AxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'
import type { ApiResponse } from '@/types/common'

declare module 'axios' {
  interface AxiosRequestConfig {
    /** 请求失败时是否静默（不弹红色错误提示） */
    silent?: boolean
  }
}

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '',
  timeout: 60000,
})

/** 业务错误（code !== 0） */
export class ApiError extends Error {
  code: number
  constructor(code: number, message: string) {
    super(message)
    this.code = code
  }
}

/** 是否需要全局提示（false 表示静默处理） */
let silentMode = false
export function setSilent(v: boolean) { silentMode = v }

http.interceptors.response.use(
  (response) => {
    const body = response.data as ApiResponse
    const silent = (response.config as { silent?: boolean })?.silent || silentMode
    // 二进制流（下载）直接返回
    if (body instanceof Blob) return body as unknown as typeof response
    if (body && typeof body === 'object' && 'code' in body) {
      if (body.code === 0) {
        return body as unknown as typeof response
      }
      if (!silent) {
        ElMessage.error(body.message || '操作失败')
      }
      throw new ApiError(body.code, body.message || '操作失败')
    }
    return body as unknown as typeof response
  },
  (error: AxiosError) => {
    const status = error.response?.status
    let msg = error.message || '网络错误'
    if (status === 401) msg = '未认证或登录已过期'
    if (status === 404) msg = '接口不存在'
    if (status === 500) msg = '服务内部错误'
    if (!error.response) msg = '无法连接到服务器，请检查后端是否已启动'
    if (!(error.config as { silent?: boolean })?.silent && !silentMode) ElMessage.error(msg)
    throw new ApiError(status || -1, msg)
  }
)

/** 泛型请求：解包 data 并返回 */
export async function request<T>(config: AxiosRequestConfig): Promise<T> {
  const res = await http.request<unknown, { code: number; data: T; message: string }>(config)
  return res.data as T
}

/** GET */
export function get<T>(url: string, params?: Record<string, unknown>, config?: AxiosRequestConfig): Promise<T> {
  return request<T>({ ...config, method: 'GET', url, params })
}

/** POST JSON */
export function post<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
  return request<T>({ ...config, method: 'POST', url, data })
}

/** PUT JSON */
export function put<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> {
  return request<T>({ ...config, method: 'PUT', url, data })
}

/** DELETE */
export function del<T>(url: string, params?: Record<string, unknown>, config?: AxiosRequestConfig): Promise<T> {
  return request<T>({ ...config, method: 'DELETE', url, params })
}

/** FormData 上传 */
export function upload<T>(url: string, formData: FormData): Promise<T> {
  return request<T>({
    method: 'POST',
    url,
    data: formData,
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

/** 从 Content-Disposition 解析文件名 */
function parseFileName(disposition: string | null): string {
  if (!disposition) return 'download'
  const utf8 = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (utf8) return decodeURIComponent(utf8[1])
  const plain = disposition.match(/filename="?([^";]+)"?/i)
  return plain ? plain[1] : 'download'
}

/** 下载二进制（返回文件名） */
export async function download(url: string, params?: Record<string, unknown>, data?: unknown): Promise<string> {
  const res = await http.request<unknown, { data: Blob; headers: Record<string, string> }>({
    method: data !== undefined ? 'POST' : 'GET',
    url,
    params,
    data,
    responseType: 'blob',
  })
  const fileName = parseFileName(res.headers?.['content-disposition'] || null)
  const blobUrl = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = blobUrl
  a.download = fileName
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(blobUrl)
  return fileName
}
