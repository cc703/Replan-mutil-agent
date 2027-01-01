<script setup lang="ts">
import ExampleBoard from '../components/example-board.vue'
import Icon from '../components/icon.vue'
defineProps<{ preview?: boolean }>()
</script>
<template>
  <ExampleBoard v-if="preview" sim />
  <template v-else>
    <div class="page-head"><h1>仿真实验室</h1></div>
    <section class="panel welcome">
      <span class="instrument art-0" aria-hidden="true"></span>
      <h2>查看设备运行过程</h2>
      <p class="muted">仿真运行控制未实现。可以回放只读示例，或前往重规划工作台手动注入事件。</p>
      <div class="actions">
        <RouterLink class="btn primary" to="/sim?preview=1"><Icon name="play" :size="16"/>示例回放</RouterLink>
        <RouterLink class="btn" to="/workbench">重规划工作台 <Icon name="arrow"/></RouterLink>
      </div>
    </section>
  </template>
</template>
