/** 目录接口：/knowledge/directory 系列 */
import { get, post, put, del } from './http'
import type { PageData } from '@/types/common'
import type { DirectoryCreateReq, DirectoryResp, DirectoryUpdateReq } from '@/types/file'

export function createDirectory(data: DirectoryCreateReq) {
  return post<DirectoryResp>('/knowledge/directory', data)
}

export function updateDirectory(directoryId: string, data: DirectoryUpdateReq) {
  return put<DirectoryResp>(`/knowledge/directory/${directoryId}`, data)
}

export function deleteDirectory(directoryId: string) {
  return del<null>(`/knowledge/directory/${directoryId}`)
}

export function listDirectories(page = 1, pageSize = 100) {
  return get<PageData<DirectoryResp>>('/knowledge/directory/list', { page, page_size: pageSize })
}

export function getDirectory(directoryId: string) {
  return get<DirectoryResp>(`/knowledge/directory/${directoryId}`)
}
