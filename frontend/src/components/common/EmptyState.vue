<template>
  <el-empty :description="description">
    <template v-if="$slots.default"><slot /></template>
  </el-empty>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ description?: string }>(), {
  description: '暂无数据',
})
</script>
