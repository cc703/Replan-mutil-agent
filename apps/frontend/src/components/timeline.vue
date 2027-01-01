<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import moment, { type MomentInput } from 'moment'
import { Timeline } from 'vis-timeline/standalone'
import 'vis-timeline/styles/vis-timeline-graph2d.min.css'
import { timelineRows, type Change } from '../timeline'
import { displayDate } from '../state'
import type { Schedule } from '../types'
import Icon from './icon.vue'

const props = defineProps<{ view: Schedule; changes?: Change[] }>()
const container = ref<HTMLElement>()
const tab = ref<'chart' | 'list'>('chart')
const rows = computed(() => timelineRows(props.view, props.changes ?? []))
const labels: Record<string, string> = {
  task: '任务', old: '原安排', new: '新安排', late: '延期', closed: '关闭',
  maint: '维护', fault: '故障', running: '运行中',
}
const legend = computed(() => Object.entries(labels).filter(([key]) => rows.value.items.some(t => t.className === key)))
const selected = ref('')
const detail = computed(() => rows.value.items.find(item => item.id === selected.value))
let timeline: Timeline | undefined
function plainText(content: string): HTMLElement {
  const node = document.createElement('span')
  node.textContent = content
  node.title = content
  return node
}
function initialRange(items: { start: string; end: string }[]) {
  let from = Infinity
  let to = -Infinity
  for (const item of items) {
    from = Math.min(from, Date.parse(item.start))
    to = Math.max(to, Date.parse(item.end))
  }
  if (!(to > from)) return {}
  const pad = (to - from) * .02
  return { start: new Date(from - pad), end: new Date(to + pad) }
}
function render() {
  if (!container.value) return
  selected.value = ''
  timeline?.destroy()
  // vis converts the date fields in the supplied objects. Keep the list's ISO strings intact.
  const items = rows.value.items.map(item => ({ ...item }))
  timeline = new Timeline(container.value, items, rows.value.groups, {
    ...initialRange(items),
    editable: false,
    showCurrentTime: false,
    maxHeight: '520px',
    orientation: 'top',
    margin: { item: { horizontal: 4, vertical: 15 }, axis: 14 },
    horizontalScroll: true,
    zoomKey: 'ctrlKey',
    template: item => plainText(item?.type === 'background' ? labels[item.className] || item.content : item?.content ?? ''),
    groupTemplate: group => plainText(group?.content ?? ''),
    moment: (date?: MomentInput) => moment(date).utcOffset(480),
    format: {
      minorLabels: { minute: 'HH:mm', hour: 'HH:mm', weekday: 'D 日', day: 'D 日', month: 'M 月' },
      majorLabels: { second: 'YYYY-MM-DD HH:mm', minute: 'YYYY-MM-DD', hour: 'YYYY-MM-DD', weekday: 'YYYY 年 M 月', day: 'YYYY 年 M 月' },
    },
  })
  timeline.on('select', ({ items }) => { selected.value = String(items[0] ?? '') })
}
onMounted(render)
watch(rows, render)
watch(tab, async () => { if (tab.value === 'chart') { await nextTick(); timeline?.redraw() } })
onBeforeUnmount(() => timeline?.destroy())
</script>

<template>
  <div class="live-bar">
    <div class="segmented">
      <button type="button" :aria-pressed="tab === 'chart'" @click="tab = 'chart'"><Icon name="bars" :size="15"/>甘特图</button>
      <button type="button" :aria-pressed="tab === 'list'" @click="tab = 'list'"><Icon name="list" :size="16"/>列表</button>
    </div>
    <span>北京时间（UTC+08:00）</span>
    <div v-if="tab === 'chart'" class="chart-tools">
      <button type="button" class="icon-btn" aria-label="缩小时间轴" @click="timeline?.zoomOut(.5)"><Icon name="minus" :size="16"/></button>
      <button type="button" class="zoom" @click="timeline?.fit()">适应</button>
      <button type="button" class="icon-btn" aria-label="放大时间轴" @click="timeline?.zoomIn(.5)"><Icon name="plus" :size="16"/></button>
    </div>
  </div>
  <div v-show="tab === 'chart'">
    <div ref="container" class="timeline" aria-label="设备排程时间线"></div>
    <div class="legend live-key" aria-label="时间线图例">
      <span v-for="[key, label] of legend" :key="key" :class="key">{{ label }}</span>
    </div>
    <p v-if="detail" role="status">{{ detail.content }} · {{ detail.group }} · {{ displayDate(detail.start) }} – {{ displayDate(detail.end) }}</p>
    <p v-else class="muted live-hint">拖动查看时段 · Ctrl + 滚轮缩放 · 点击任务查看详情</p>
  </div>
  <div v-if="tab === 'list'" class="table-scroll">
    <table><thead><tr><th>设备</th><th>任务 / 窗口</th><th>类型</th><th>开始</th><th>结束</th></tr></thead>
      <tbody><tr v-for="row in rows.items" :key="row.id">
        <td>{{ row.group }}</td><td>{{ row.content }}</td><td>{{ labels[row.className] }}</td>
        <td>{{ displayDate(row.start) }}</td><td>{{ displayDate(row.end) }}</td>
      </tr></tbody>
    </table>
  </div>
</template>
<style src="../timeline.css"></style>
