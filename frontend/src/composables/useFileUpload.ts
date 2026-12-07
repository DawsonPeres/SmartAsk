/** 文件上传复用：选择文件、上传中状态、结果回调 */
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { uploadFile, batchUploadFiles } from '@/api/file'

export function useFileUpload(onSuccess?: (files: { file_id: string; file_name: string }[]) => void) {
  const uploading = ref(false)
  const progress = ref(0)

  async function upload(file: File, directoryId?: string | null) {
    uploading.value = true
    progress.value = 0
    try {
      const res = await uploadFile(file, directoryId)
      ElMessage.success(`文件 ${res.file_name} 上传成功`)
      onSuccess?.([{ file_id: res.file_id, file_name: res.file_name }])
    } catch (e) {
      // 错误已由 http 拦截器提示
    } finally {
      uploading.value = false
      progress.value = 100
    }
  }

  async function uploadBatch(files: File[], directoryId?: string | null) {
    uploading.value = true
    progress.value = 0
    try {
      const res = await batchUploadFiles(files, directoryId)
      ElMessage.success(`成功上传 ${res.length} 个文件`)
      onSuccess?.(res.map((r) => ({ file_id: r.file_id, file_name: r.file_name })))
    } catch (e) {
      // 已提示
    } finally {
      uploading.value = false
      progress.value = 100
    }
  }

  return { uploading, progress, upload, uploadBatch }
}
