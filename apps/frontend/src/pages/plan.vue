<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref } from 'vue'
import { errorText, request } from '../api'
import { labPath } from '../state'
import type { Lab, Version } from '../types'
import ExampleBoard from '../components/example-board.vue'
import Icon from '../components/icon.vue'

import DeviceArt from '../components/device-art.vue'

const Timeline = defineAsyncComponent(() => import('../components/timeline.vue'))
const props = defineProps<{ preview?: boolean }>()
const plan = ref<Version>()
const loaded = ref(false)
const error = ref('')
const view = computed(() => plan.value?.status !== 'NEEDS_REPLAN' ? plan.value?.view : undefined)
const summary = computed(() => {
  if (!view.value) return []
  const data = view.value
  return data.devices.map(item => {
    const id = typeof item === 'string' ? item : item.id
    return {
      id, type: typeof item === 'string' ? '' : item.type,
      name: typeof item === 'string' ? id : item.name || id,
      count: data.assignments.filter(a => a.device_id === id).length,
      windows: data.blocked.filter(w => w.device_id === id).length,
    }
  })
})
const selected = ref('')
const filtered = computed(() => {
  const data = view.value
  if (!data || !selected.value) return data
  return {
    devices: data.devices.filter(d => (typeof d === 'string' ? d : d.id) === selected.value),
    assignments: data.assignments.filter(a => a.device_id === selected.value),
    blocked: data.blocked.filter(b => b.device_id === selected.value),
  }
})
async function load() {
  error.value = ''
  loaded.value = false
  plan.value = undefined
  selected.value = ''
  const base = labPath()
  try {
    const lab = await request<Lab>(base)
    if (lab.active_version_no > 0) plan.value = await request<Version>(base + '/plans/' + lab.active_version_no)
    loaded.value = true
  } catch (cause) { error.value = errorText(cause) }
}
onMounted(() => { if (!props.preview) void load() })
</script>
<template>
  <ExampleBoard v-if="preview" />
  <template v-else>
    <div class="page-head board-head">
      <div class="board-title">
        <h1>设备计划</h1>
        <span v-if="view" class="summary">{{ view.devices.length }} 台设备<i></i>{{ view.assignments.length }} 项任务</span>
      </div>
      <div class="actions">
        <button class="btn" :disabled="!loaded && !error" @click="load"><Icon name="refresh" :size="16"/>刷新</button>
        <RouterLink class="btn primary" to="/workbench"><Icon name="work" :size="17"/>重规划工作台</RouterLink>
      </div>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="!loaded" role="status">正在加载…</p>
    <template v-else-if="plan">
      <section v-if="view" class="live-devices" aria-label="按设备筛选">
        <button v-for="d in summary" :key="d.id" :aria-pressed="selected === d.id" @click="selected = selected === d.id ? '' : d.id">
          <DeviceArt :kind="d.type" />
          <div><strong>{{ d.name }}</strong><small v-if="d.name !== d.id">{{ d.id }}</small>
            <small v-if="d.type">{{ d.type }}</small>
            <span class="facts">{{ d.count }} 项任务 · {{ d.windows }} 个设备窗口</span>
          </div>
        </button>
      </section>
      <section class="panel">
        <div class="section-heading"><h2>当前正式计划 · v{{ plan.version_no }}</h2>
          <button v-if="selected" class="filter-tag" @click="selected = ''">全部设备 <Icon name="close" :size="14"/></button>
        </div>
        <p v-if="plan.status === 'NEEDS_REPLAN'" class="notice">当前事实下的计划需重规划。</p>
        <Timeline v-else-if="filtered" :view="filtered" />
        <RouterLink v-if="!view" to="/workbench">前往重规划工作台</RouterLink>
      </section>
    </template>
    <section v-else class="panel welcome">
      <span class="instrument art-2" aria-hidden="true"></span>
      <h2>尚未提交初始计划。</h2>
      <p class="muted">在工作台生成候选方案，确认提交后即可查看设备排程。</p>
      <RouterLink class="btn primary" to="/workbench">前往重规划工作台 <Icon name="arrow"/></RouterLink>
    </section>
  </template>
</template>
<style scoped>
.live-devices { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(237px,100%),1fr)); gap: 12px; margin-bottom: 20px; max-height: 300px; overflow: auto; }
.live-devices button { display: flex; align-items: center; text-align: left; gap: 14px; background: white; padding: 18px; border: 1px solid var(--line); border-radius: 12px; overflow-wrap: anywhere; }
.live-devices button[aria-pressed=true], .live-devices button:hover { border-color: var(--accent); }
.live-devices strong { font-size: 17px; }
.live-devices .facts { display: block; font-size: 13px; margin-top: 6px; color: #435373; }
.live-devices button { background: linear-gradient(120deg, #f8fbff, white 65%); }
.live-devices button :deep(.device-art) { width: 74px; }
.live-devices small { display: block; color: var(--muted); margin-top: 4px; }
</style>
