<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Icon from './icon.vue'
import ExampleChart from './example-chart.vue'
import { currentDevices, end, example, initialMinute, labels, minuteText, start } from '../sample'

defineProps<{ sim?: boolean }>()
const minute = ref(initialMinute)
const playing = ref(false)
const focus = ref('')
const devices = computed(() => currentDevices(minute.value))
const selected = computed(() => devices.value.find(d => d.id === focus.value))
const count = example.filter(slot => !slot.maintenance).length
let timer: ReturnType<typeof setInterval> | undefined
watch(playing, active => {
  clearInterval(timer)
  if (!active) return
  if (minute.value >= end) minute.value = start
  timer = setInterval(() => {
    minute.value = Math.min(end, minute.value + 5)
    if (minute.value === end) playing.value = false
  }, 850)
})
onBeforeUnmount(() => clearInterval(timer))
function seek(value: number) {
  playing.value = false
  minute.value = Math.min(end, Math.max(start, value))
}
function select(id: string) {
  focus.value = focus.value === id ? '' : id
}
</script>

<template>
  <div class="page-head board-head">
    <div class="board-title">
      <h1>{{ sim ? '仿真实验室' : '设备计划' }}</h1>
      <span class="summary">{{ devices.length }} 台设备<i></i>{{ count }} 项任务</span>
    </div>
    <div class="actions">
      <div class="play-time" title="示例时间（北京时间）"><Icon name="timer" :size="17"/> {{ minuteText(minute) }}
        <button aria-label="重置示例时间" title="重置示例时间" @click="seek(initialMinute)"><Icon name="reset" :size="15"/></button>
      </div>
      <button class="btn primary" @click="playing = !playing"><Icon :name="playing ? 'pause' : 'play'" :size="16"/>
        {{ playing ? '暂停回放' : minute >= end ? '重新播放' : '播放演示' }}
      </button>
    </div>
  </div>
  <section v-if="sim" class="panel sim-seek">
    <h2>排程回放</h2>
    <p class="muted">拖动时间查看示例设备的状态变化。仿真运行控制未实现，回放不会生成或修改计划。</p>
    <div class="actions"><span>08:00</span>
      <input type="range" aria-label="回放时间" :aria-valuetext="minuteText(minute)" :min="start" :max="end" step="5" :value="minute" @input="seek(Number(($event.target as HTMLInputElement).value))">
      <span>18:00</span>
    </div>
  </section>
  <section class="device-row" aria-label="示例设备">
    <button v-for="d in devices" :key="d.id" class="machine" :class="d.state"
      :aria-pressed="focus === d.id" :title="(focus === d.id ? '显示全部设备' : '查看排程 · ' + d.name)" @click="select(d.id)">
      <span class="machine-head"><span class="machine-name">{{ d.name }}</span><span class="state" :class="d.state">{{ labels[d.state] }}</span></span>
      <span class="machine-id">{{ d.id }}</span>
      <span class="instrument" :class="'art-' + d.art" aria-hidden="true"></span>
      <span class="machine-sub">
        <span>{{ d.current?.name ?? (d.next ? '下个任务' : '无后续任务') }}</span>
        <b v-if="d.current">{{ d.percent }}%</b>
        <b v-else-if="d.next">{{ minuteText(d.next.from) }}</b>
      </span>
      <span class="progress"><i :style="{width: d.percent + '%'}"></i></span>
    </button>
  </section>
  <ExampleChart :minute="minute" :filter="selected?.id" @reset="focus = ''" @seek="seek" @inspect="playing = false" />
</template>
