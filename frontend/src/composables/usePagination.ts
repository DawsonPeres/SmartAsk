/** 分页复用：提供 page/pageSize/total/加载与翻页方法 */
import { ref, computed } from 'vue'

export function usePagination(initialPageSize = 20) {
  const page = ref(1)
  const pageSize = ref(initialPageSize)
  const total = ref(0)
  const loading = ref(false)

  const pagination = computed(() => ({
    currentPage: page.value,
    pageSize: pageSize.value,
    total: total.value,
  }))

  function onPageChange(p: number) {
    page.value = p
  }

  function onSizeChange(size: number) {
    pageSize.value = size
    page.value = 1
  }

  function reset() {
    page.value = 1
  }

  return { page, pageSize, total, loading, pagination, onPageChange, onSizeChange, reset }
}
