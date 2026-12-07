/** 文件/目录类型：与 app/schemas/file.py 对齐 */
import type { FileStatus, FileType, PageData } from './common'

export interface DirectoryResp {
  directory_id: string
  name: string
  parent_id: string | null
  create_at?: string | null
}

export interface DirectoryCreateReq {
  name: string
  parent_id?: string | null
}

export interface DirectoryUpdateReq {
  name?: string | null
  parent_id?: string | null
}

export interface FileListResp {
  file_id: string
  file_name: string
  file_type: FileType
  file_size: number
  file_url: string
  status: FileStatus
  create_at?: string | null
}

export interface FileDetailResp extends FileListResp {
  file_path?: string | null
  download_url?: string | null
}

export interface FileUploadResp {
  file_id: string
  file_name: string
  file_url: string
  file_size: number
}

export interface FileListData extends PageData<FileListResp> {}

export interface FileDetailData extends FileDetailResp {}
