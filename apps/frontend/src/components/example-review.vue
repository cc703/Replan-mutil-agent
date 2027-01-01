<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './icon.vue'
import { example, minuteText } from '../sample'

defineProps<{ versions?: boolean }>()
const task = example.find(s => s.id === 'T-017')!
const downtime = example.find(s => s.maintenance)!
const step = ref(0)
const stages = [
  { name: '登记维护', text: '核对设备、开始和结束时间。L1 确认后，维护窗口才会成为调度约束。' },
  { name: '对比排程', text: '检查受影响的任务。这个例子保留了检测设备和时长，将开始时间移到维护结束之后。' },
  { name: '确认方案', text: '正式操作时，只有通过独立校验的候选可以提交。核对差异，完成 L2 确认后再提交。' },
]
const details = computed(() => stages[step.value])
</script>
<template>
  <div class="page-head">
    <h1>{{ versions ? '版本与审计' : '重规划工作台' }}</h1>
    <p>用一次设备维护了解{{ versions ? '版本差异' : '重规划流程' }}。以下为静态示意，不会执行求解或写入记录。</p>
  </div>
  <section v-if="!versions" class="panel walkthrough">
    <div class="stage-picker">
      <button v-for="(stage, i) in stages" :key="stage.name" :aria-pressed="step === i" @click="step = i">
        <b>{{ i + 1 }}</b>{{ stage.name }}
      </button>
    </div>
    <p>{{ details.text }}</p>
  </section>
  <section class="panel">
    <div class="section-heading"><h2>维护前后对比</h2><span class="count-pill">示例 · 1 项任务</span></div>
    <div class="example-focus">
      <span class="instrument art-4" aria-hidden="true"></span>
      <div><strong>{{ downtime.device.name }}</strong><p>{{ downtime.device.id }} · 维护时段 {{ minuteText(downtime.from) }} – {{ minuteText(downtime.to) }}</p></div>
    </div>
    <div class="comparison" aria-label="吸光度检测时段对比">
      <div class="comp-row"><strong>调整前</strong><div>
        <span class="underlay">维护</span><span class="before">{{ task.name }}</span>
      </div></div>
      <div class="comp-row"><strong>调整后</strong><div>
        <span class="underlay">维护</span><span class="after">{{ task.name }}</span>
      </div></div>
      <div class="comp-row"><span></span><div class="ticks"><span v-for="hour in [9,10,11,12,13,14]" :key="hour">{{ hour }}:00</span></div></div>
    </div>
    <p class="muted">原任务安排在 10:30 – 12:30，与维护重叠 60 分钟。调整至 {{ minuteText(task.from) }} – {{ minuteText(task.to) }}，检测时长保持 120 分钟。</p>
    <RouterLink class="btn" to="/plan?preview=1">查看示例排程 <Icon name="arrow" :size="16"/></RouterLink>
  </section>
  <section v-if="versions" class="panel">
    <h2>决策日志</h2><p class="muted">只读示例不产生正式版本或决策记录。切换到已连接的实验室可查看真实历史。</p>
  </section>
</template>
<style scoped>
.stage-picker { display: flex; gap: 12px; }
.stage-picker button { display: inline-flex; gap: 10px; align-items: center; padding: 10px 14px; border-radius: 8px; color: var(--muted); }
.stage-picker button[aria-pressed=true] { color: var(--accent); background: var(--tint); }
.stage-picker b { display: grid; place-items: center; border-radius: 50%; width: 22px; height: 22px; background: #eaf0f8; font-size: 12px; }
.stage-picker button[aria-pressed=true] b { color: white; background: var(--accent); }
.walkthrough p { margin-top: 18px; }
.example-focus { display: flex; align-items: center; gap: 18px; }
.example-focus p { margin: 4px 0; color: var(--muted); }
.example-focus .instrument { width: 94px; }
.comparison { padding: 14px; background: #f8faff; border-radius: 9px; margin-block: 12px; }
.comp-row { display: grid; grid-template-columns: 80px 1fr; align-items: center; color: #465772; font-size: 13px; }
.comp-row > div { background: linear-gradient(to right, var(--line) 1px, transparent 1px) 0 0 / calc(100% / 6) 100%; position: relative; height: 60px; }
.comp-row > div:not(.ticks) span { position: absolute; border-radius: 6px; padding: 6px 9px; top: 12px; white-space: nowrap; }
.comp-row .underlay { left: calc(100% / 6); width: 25%; background: repeating-linear-gradient(-45deg,#fff0d4 0 5px,#ffe5b2 5px 8px); color: #86490a; }
.comp-row .before { left: 25%; width: calc(100% / 3); background: #ffced5cd; color: #981a3e; text-align: center; }
.comp-row .after { left: calc(100% * 190 / 360); width: calc(100% / 3); background: #dbe9ff; color: #2452cd; text-align: center; }
.comp-row .ticks { height: auto; display: flex; background: none; font-size: 12px; color: var(--muted); }
.ticks span { flex: 1; }
@media (max-width: 680px) {
  .stage-picker { gap: 0; justify-content: space-between; }
  .stage-picker button { gap: 4px; font-size: 12px; padding: 6px; flex-direction: column; }
  .comp-row { grid-template-columns: 50px 1fr; font-size: 11px; }
  .comp-row .ticks { font-size: 10px; }
  .comp-row > div:not(.ticks) span { padding-inline: 2px; }
  .comp-row > div .underlay { top: 0; text-align: left; }
  .comp-row > div:not(.ticks) .before { top: 25px; }
  .example-focus .instrument { width: 65px; }
}
</style>
