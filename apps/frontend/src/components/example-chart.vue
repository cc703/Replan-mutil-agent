<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { end, example, instruments, labels, minuteText, phase, start, type ExampleItem } from '../sample'
import Icon from './icon.vue'

const props = defineProps<{ minute: number; filter?: string }>()
const emit = defineEmits<{ reset: []; seek: [number]; inspect: [] }>()
const tab = ref<'chart' | 'list'>('chart')
const expanded = ref(false)
const zoom = ref(1)
const canvas = ref<HTMLElement>()
const panel = ref<HTMLElement>()
const inspect = ref<ExampleItem>()
const dialog = ref(false)
const hours = Array.from({ length: (end - start) / 60 }, (_, i) => start + i * 60)
const legend = ['done', 'active', 'waiting', 'maintenance'] as const
const shown = computed(() => instruments.filter(d => !props.filter || d.id === props.filter))
const slots = computed(() => example.filter(row => !props.filter || row.device.id === props.filter).sort((a, b) => a.from - b.from))
const position = (value: number) => (100 * (value - start) / (end - start)) + '%'
function open(item: ExampleItem) {
  emit('inspect')
  inspect.value = item
  dialog.value = true
}
function jump(e: MouseEvent) {
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  const raw = start + ((e.clientX - rect.left) / rect.width) * (end - start)
  emit('seek', Math.round(raw / 5) * 5)
}
async function focusTime() {
  await nextTick()
  const el = canvas.value
  if (!el) return
  const axis = el.querySelector<HTMLElement>('.scale')
  if (axis) el.scrollLeft = axis.offsetWidth * (props.minute - start) / (end - start) - (el.clientWidth - axis.offsetLeft) / 2
}
watch(() => props.minute, () => {
  const el = canvas.value
  if (!el) return
  const mark = el.querySelector('.marker')?.getBoundingClientRect()
  const area = el.getBoundingClientRect()
  const labelWidth = el.querySelector('.row-label')?.clientWidth ?? 0
  if (mark && (mark.left > area.right - 24 || mark.left < area.left + labelWidth + 24)) void focusTime()
}, { flush: 'post' })
function toggleExpanded() {
  expanded.value = !expanded.value
  nextTick(() => { panel.value?.focus({preventScroll: true}); void focusTime() })
}
</script>

<template>
  <section ref="panel" class="panel chart" :class="{ expanded }" tabindex="-1" aria-label="任务排程" @keydown.esc="expanded && toggleExpanded()">
    <div class="chart-bar">
      <h2>任务排程</h2>
      <button v-if="filter" class="filter-tag" @click="emit('reset')">{{ shown[0]?.name }} <Icon name="close" :size="14"/></button>
      <div class="segmented">
        <button :aria-pressed="tab === 'chart'" @click="tab = 'chart'"><Icon name="bars" :size="15"/>甘特图</button>
        <button :aria-pressed="tab === 'list'" @click="tab = 'list'"><Icon name="list" :size="16"/>列表</button>
      </div>
      <div class="spacer"></div>
      <div v-if="tab === 'chart'" class="chart-tools">
        <button class="icon-btn" aria-label="缩小时间轴" title="缩小时间轴" :disabled="zoom === 1" @click="zoom -= .5; focusTime()"><Icon name="minus" :size="16"/></button>
        <button class="zoom" title="重置缩放" @click="zoom = 1">{{ zoom * 100 }}%</button>
        <button class="icon-btn" aria-label="放大时间轴" title="放大时间轴" :disabled="zoom === 3" @click="zoom += .5; focusTime()"><Icon name="plus" :size="16"/></button>
      </div>
      <button class="expand-btn icon-btn" :aria-label="expanded ? '退出全屏' : '全屏查看'" :title="expanded ? '退出全屏' : '全屏查看'" @click="toggleExpanded">
        <Icon :name="expanded ? 'small' : 'full'" :size="18"/>
      </button>
    </div>
    <div v-if="tab === 'chart'" ref="canvas" class="chart-scroll" tabindex="0" aria-label="示例设备甘特图">
      <div class="chart-grid" :style="{width: (zoom * 100) + '%', '--rows': shown.length}">
        <div class="row-label axis-label">设备名称</div>
        <div class="scale" title="点击刻度定位回放时间" @click="jump" role="slider" tabindex="0"
          aria-label="示例时间" :aria-valuemin="start" :aria-valuemax="end" :aria-valuenow="minute" :aria-valuetext="minuteText(minute)"
          @keydown.left.prevent="emit('seek', minute - 5); focusTime()" @keydown.right.prevent="emit('seek', minute + 5); focusTime()"
          @keydown.home.prevent="emit('seek', start); focusTime()" @keydown.end.prevent="emit('seek', end); focusTime()">
          <span v-for="hour in hours" :key="hour" :class="{ obscured: minute - hour >= -10 / zoom && minute - hour < 50 / zoom }">{{ minuteText(hour) }}</span>
          <span class="marker" :style="{left: position(minute)}">
            <b :class="{atStart: minute < start + 20, atEnd: minute > end - 20}">{{ minuteText(minute) }}</b>
          </span>
        </div>
        <template v-for="device in shown" :key="device.id">
          <div class="row-label">
            <span class="instrument" :class="'art-' + device.art" aria-hidden="true"></span>
            {{ device.name }}
          </div>
          <div class="lane" @click.self="jump">
            <button v-for="item in slots.filter(s => s.device.id === device.id)" :key="item.id"
              class="block" :class="phase(item, minute)" :title="item.name + ' · ' + minuteText(item.from) + ' – ' + minuteText(item.to)"
              :style="{left:position(item.from), width:position(start + item.to - item.from)}" @click="open(item)">
              {{ item.name }}
            </button>
          </div>
        </template>
      </div>
    </div>
    <div v-else class="table-scroll">
      <table>
        <thead><tr><th>任务 / 窗口</th><th>设备</th><th>开始</th><th>结束</th><th>时长</th><th>状态</th></tr></thead>
        <tbody><tr v-for="slot in slots" :key="slot.id">
          <td><button class="slot-link" @click="open(slot)">{{ slot.name }}</button></td>
          <td>{{ slot.device.name }}</td><td>{{ minuteText(slot.from) }}</td><td>{{ minuteText(slot.to) }}</td>
          <td>{{ slot.to - slot.from }} 分钟</td><td><span class="state" :class="phase(slot, minute)">{{ labels[phase(slot, minute)] }}</span></td>
        </tr></tbody>
      </table>
    </div>
    <div class="chart-foot">
      <div class="legend"><span v-for="key in legend" :key="key" :class="key">{{ labels[key] }}</span></div>
      <span v-if="tab === 'chart'">点击时间轴定位 · 点击色块查看详情</span>
    </div>
  </section>
  <ElDialog v-model="dialog" :title="inspect?.name" width="424px" align-center append-to-body>
    <template v-if="inspect">
      <div class="inspect-device">
        <span class="instrument" :class="'art-' + inspect.device.art"></span>
        <div><strong>{{ inspect.device.name }}</strong><div class="muted">{{ inspect.device.id }}</div></div>
        <span class="state" :class="phase(inspect, minute)">{{ labels[phase(inspect, minute)] }}</span>
      </div>
      <dl class="inspect-data">
        <dt>{{ inspect.maintenance ? '维护编号' : '任务编号' }}</dt><dd>{{ inspect.id }}</dd>
        <dt>安排时段</dt><dd>{{ minuteText(inspect.from) }} – {{ minuteText(inspect.to) }}</dd>
        <dt>时长</dt><dd>{{ inspect.to - inspect.from }} 分钟</dd>
      </dl>
      <p class="muted">示例实验室 · 只读预览</p>
      <button class="btn primary" @click="emit('seek', inspect.from); dialog = false">定位到开始时间</button>
    </template>
  </ElDialog>
</template>
