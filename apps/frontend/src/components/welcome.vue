<script setup lang="ts">
import { computed } from 'vue'
import Icon from './icon.vue'
const props = defineProps<{ path: string }>()
const pages: Record<string, [string, string, string, number]> = {
  '/workbench': ['重规划工作台', '从第一份排程开始', '导入实验室后，生成初始计划。遇到设备停机或急件时，可以在这里对比调整方案。', 2],
  '/chat': ['调度对话', '今天需要调整什么？', '连接实验室后，可以用自然语言描述设备停机、急件插入或截止期变更。', 5],
  '/versions': ['版本与审计', '还没有计划记录', '选择已连接的实验室，查看每次提交的任务差异、决策记录和可回滚版本。', 4],
  '/resources': ['资源管理', '查看实验室资源', '选择实验室或导入实例后，可以在这里核对设备、人员与不可用时段。', 1],
  '/tasks': ['任务管理', '查看实验任务', '导入实例后，可以按任务、实验或兼容设备检索任务。', 0],
  '/plan': ['设备计划', '开始调度', '选择一个实验室，或导入实例创建第一个实验室。', 1],
}
const info = computed(() => pages[props.path] ?? pages['/plan'])
</script>
<template>
  <div class="page-head"><h1>{{ info[0] }}</h1></div>
  <section class="panel welcome">
    <span class="instrument" :class="'art-' + info[3]" aria-hidden="true"></span>
    <h2>{{ info[1] }}</h2><p class="muted">{{ info[2] }}</p>
    <div class="actions">
      <RouterLink class="btn primary" to="/import"><Icon name="upload" />导入实例</RouterLink>
      <RouterLink class="btn" :to="(['/resources', '/tasks'].includes(path) ? path : '/plan') + '?preview=1'">浏览只读示例</RouterLink>
    </div>
  </section>
</template>
