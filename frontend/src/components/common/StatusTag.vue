<template>
  <el-tag :type="option.type" size="small">{{ option.label }}</el-tag>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { fileStatusOption, reviewStatusOption } from '@/utils/format'
import type { FileStatus, ReviewStatus } from '@/types/common'

const props = defineProps<{
  kind: 'file' | 'review'
  value: FileStatus | ReviewStatus | string
}>()

const option = computed(() =>
  props.kind === 'file' ? fileStatusOption(props.value as FileStatus) : reviewStatusOption(props.value as ReviewStatus)
)
</script>
