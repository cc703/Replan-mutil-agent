<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { errorText, request } from '../api'
import { labPath, pretty } from '../state'
import type { Json } from '../types'
import { example, instruments, minuteText } from '../sample'
import DeviceArt from '../components/device-art.vue'
import Icon from '../components/icon.vue'

const props = defineProps<{ preview?: boolean }>()
const route = useRoute()
const taskPage = computed(() => route.path === '/tasks')
const data = ref<Record<string, Json[]>>()
const error = ref('')
const query = ref('')
const keyword = computed(() => query.value.trim().toLocaleLowerCase())
type Table = { key: string; name: string; cols: Record<string, string> }
const tables = computed((): Table[] => {
  if (props.preview) return taskPage.value ? [
    { key: 'tasks', name: '示例任务', cols: { id: '编号', name: '任务', device: '设备', device_id: '设备编号', from: '开始时间', to: '结束时间', duration: '时长' } },
  ] : [
    { key: 'devices', name: '设备', cols: { id: '编号', name: '设备名称', count: '任务数', first: '首项任务开始', last: '末项任务结束' } },
    { key: 'blocked', name: '设备窗口', cols: { device: '设备', name: '类型', from: '开始时间', to: '结束时间', duration: '时长' } },
  ]
  return taskPage.value ? [
    { key: 'tasks', name: '任务', cols: { id: '任务', experiment_id: '实验', type: '类型', duration: '时长（槽）', release: '释放（槽）', deadline: '截止（槽）', deadline_level: '截止级别', compatible_devices: '兼容设备', status: '状态' } },
  ] : [
    { key: 'devices', name: '设备', cols: { id: '设备', type: '类型', capacity: '容量', capabilities: '能力' } },
    { key: 'persons', name: '人员', cols: { id: '人员', skills: '技能' } },
    { key: 'blocked', name: '设备窗口', cols: { device_id: '设备', kind: '类型', start: '开始（槽）', end: '结束（槽）' } },
  ]
})
function sampleInventory() {
  const items = example.map(s => ({ id: s.id, name: s.name, device: s.device.name, device_id: s.device.id, art: s.device.art,
    from: minuteText(s.from), to: minuteText(s.to), duration: (s.to - s.from) + ' 分钟', maintenance: s.maintenance }))
  const tasks = items.filter(item => !item.maintenance)
  return {
    tasks, blocked: items.filter(item => item.maintenance),
    devices: instruments.map(d => {
      const all = tasks.filter(t => t.device_id === d.id)
      return { ...d, count: all.length, first: all[0]?.from, last: all.at(-1)?.to }
    }),
  }
}
onMounted(async () => {
  if (props.preview) { data.value = sampleInventory(); return }
  try { data.value = await request<Record<string, Json[]>>(labPath('/instance')) }
  catch (cause) { error.value = errorText(cause) }
})
const terms: Record<string, Record<string, string>> = {
  deadline_level: { NEGOTIABLE: '可协商', HARD: '硬截止', SOFT: '软截止' },
  status: { PENDING: '待处理', RUNNING: '运行中', COMPLETED: '已完成', CANCELLED: '已取消' },
  kind: { CLOSED: '关闭', MAINT: '维护', FAULT: '故障', RUNNING: '运行中' },
}
function cell(value: unknown, key: string) {
  if (typeof value === 'string' && Object.hasOwn(terms, key) && Object.hasOwn(terms[key], value)) return terms[key][value]
  return value === null || value === undefined ? '—' : Array.isArray(value) ? (value.join('、') || '—') : pretty(value)
}
const results = computed(() => tables.value.map(table => ({
  ...table,
  rows: (data.value?.[table.key] ?? []).filter(row =>
    !keyword.value || Object.keys(table.cols).some(k => (cell(row[k], k) + ' ' + (row[k] ?? '')).toLocaleLowerCase().includes(keyword.value))),
})))
</script>
<template>
  <div class="page-head inventory-head">
    <h1>{{ taskPage ? '任务管理' : '资源管理' }}</h1>
    <label class="inventory-search">
      <Icon name="search" :size="17"/>
      <input v-model="query" type="search" :aria-label="taskPage ? '搜索任务' : '搜索资源'" :placeholder="taskPage ? '搜索任务或设备' : '搜索资源名称或编号'">
    </label>
  </div>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <p v-else-if="!data" role="status">正在加载…</p>
  <section v-for="table in data ? results : []" :key="table.key" class="panel inventory">
    <div class="section-heading">
      <h2>{{ table.name }}<span>{{ table.rows.length }}</span></h2>
      <span class="muted">只读</span>
    </div>
    <p v-if="!table.rows.length" class="muted">{{ keyword ? '没有匹配的记录。' : '暂无记录。' }}</p>
    <div v-else class="table-scroll">
      <table>
        <thead><tr><th v-for="(heading, key) in table.cols" :key="key">{{ heading }}</th></tr></thead>
        <tbody><tr v-for="(row, index) in table.rows" :key="index">
          <td v-for="(_, key) in table.cols" :key="key" :title="String(row[key] ?? '')">
            <span v-if="preview && (key === 'device' || (key === 'name' && table.key === 'devices'))" class="instrument" :class="'art-' + row.art" aria-hidden="true"></span>
            <DeviceArt v-if="!preview && table.key === 'devices' && key === 'id'" :kind="String(row.type ?? '')" />
            {{ cell(row[key], key) }}
          </td>
        </tr></tbody>
      </table>
    </div>
  </section>
</template>
<style scoped>
.inventory-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.inventory-search { position: relative; width: min(100%,270px); }
.inventory-search svg { position: absolute; top: 12px; left: 13px; color: var(--muted); }
.inventory-search input[type=search] { padding-left: 39px; }
.inventory h2 span { font-size: 12px; padding: 2px 8px; color: var(--accent); background: var(--tint); margin-left: 10px; border-radius: 6px; }
.inventory .section-heading > span { font-size: 12px; }
.inventory :deep(.device-art), .inventory .instrument { width: 44px; vertical-align: middle; margin-right: 10px; }
.inventory td { min-width: 98px; padding: 11px 15px; }
.inventory td:has(.instrument) { min-width: 175px; }
.inventory td:first-child { font-weight: 600; }
@media (max-width: 550px) { .inventory-search { width: 100%; } }
</style>
