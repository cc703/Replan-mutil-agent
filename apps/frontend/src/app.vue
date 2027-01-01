<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { errorText, request } from './api'
import { actor, labId, labs, saveActor, selectLab } from './state'
import type { Lab } from './types'
import Icon from './components/icon.vue'
import ExampleReview from './components/example-review.vue'
import Welcome from './components/welcome.vue'

const groups = [
  { title: '调度中心', links: [
    ['/plan', '设备计划', 'plan'], ['/workbench', '重规划工作台', 'work'],
    ['/chat', '调度对话', 'chat'], ['/versions', '版本与审计', 'history'],
  ] },
  { title: '实验管理', links: [
    ['/resources', '资源管理', 'box'], ['/tasks', '任务管理', 'tasks'],
    ['/import', '导入实例', 'upload'], ['/sim', '仿真实验室', 'sim'],
  ] },
]
const route = useRoute()
const router = useRouter()
const mobileOpen = ref(false)
const toggle = ref<HTMLButtonElement>()
const sidebar = ref<HTMLElement>()
watch(mobileOpen, async (open) => {
  await nextTick()
  if (open) sidebar.value?.querySelector<HTMLElement>('a.router-link-active:not(.brand)')?.focus()
  else toggle.value?.focus({ preventScroll: true })
})
const collapsed = ref(window.matchMedia('(min-width: 901px) and (max-width: 1090px)').matches)
const help = ref(false)
const userOpen = ref(false)
const draft = ref('')
const error = ref('')
const ready = ref(false)
const connecting = ref(false)
const offlineFile = location.protocol === 'file:'
const samplePaths = groups.flatMap(group => group.links.map(([path]) => path))
// Only a fresh, empty landing page offers an inline example. Never replace a selected lab on error.
const preview = computed(() => samplePaths.includes(route.path) && (offlineFile || route.query.preview === '1'
  || (route.path === '/plan' && !labId.value && ready.value && error.value !== '' && route.query.preview !== '0')))
const labName = computed(() => labs.value.find(l => l.lab_id === labId.value)?.name)
function destination(path: string) {
  return preview.value && samplePaths.includes(path) ? { path, query: { preview: '1' } } : { path }
}
watch(() => route.fullPath, () => {
  mobileOpen.value = false
  document.title = (groups.flatMap(g => g.links).find(x => x[0] === route.path)?.[1] || '实验室调度') + ' · RePlan'
  window.scrollTo(0, 0)
}, { immediate: true })
async function connect() {
  if (connecting.value) return
  if (offlineFile) {
    error.value = '离线文件仅供浏览'
    ready.value = true
    return
  }
  connecting.value = true
  try {
    labs.value = await request<Lab[]>('/labs')
    if (route.query.preview !== '1' && !labs.value.some(l => l.lab_id === labId.value)) {
      selectLab(labs.value[0]?.lab_id ?? '')
    }
    error.value = ''
  } catch (cause) { error.value = errorText(cause) }
  finally { ready.value = true; connecting.value = false }
}
function switchLab(e: Event) {
  const select = e.target as HTMLSelectElement
  const choice = select.selectedOptions[0]
  if (choice.dataset.action === 'preview') {
    void router.push({ path: '/plan', query: { preview: '1' } })
    return
  }
  if (choice.dataset.action === 'import') {
    select.value = preview.value ? 'sample' : 'id:' + labId.value
    void router.push('/import')
    return
  }
  selectLab(choice.value.slice(3))
  if (route.query.preview) void router.push({ path: route.path, query: { preview: '0' } })
}
function exitPreview() {
  if (!error.value && !labs.value.some(l => l.lab_id === labId.value)) selectLab(labs.value[0]?.lab_id ?? '')
  void router.push({ path: route.path, query: { preview: '0' } })
}
function toggleMenu() {
  if (mobile.matches) mobileOpen.value = !mobileOpen.value
  else collapsed.value = !collapsed.value
}
function confirmUser() {
  if (!draft.value.trim()) return
  actor.value = draft.value.trim()
  saveActor()
  userOpen.value = false
}
const mobile = window.matchMedia('(max-width: 900px)')
function closeMenu() { mobileOpen.value = false }
onMounted(async () => {
  mobile.addEventListener('change', closeMenu)
  await router.isReady()
  await connect()
})
onBeforeUnmount(() => mobile.removeEventListener('change', closeMenu))
</script>

<template>
  <div class="shell" :class="{ compact: collapsed, 'menu-open': mobileOpen }" @keydown.esc="mobileOpen = false">
    <button v-if="mobileOpen" class="scrim" aria-label="关闭菜单" @click="mobileOpen = false"></button>
    <aside id="sidebar" class="sidebar" ref="sidebar">
      <button v-if="mobileOpen" class="icon-btn menu-close" aria-label="收起导航" @click="mobileOpen = false"><Icon name="close"/></button>
      <RouterLink :to="destination('/plan')" @click="closeMenu" class="brand" aria-label="RePlan 实验室调度">
        <img src="./assets/mark.svg" alt="" width="37" height="37"><strong>RePlan</strong>
      </RouterLink>
      <nav aria-label="调度导航">
        <section v-for="group in groups" :key="group.title">
          <h2>{{ group.title }}</h2>
          <RouterLink v-for="[path, label, icon] in group.links" :key="path" :to="destination(path)"
            :title="label" :aria-label="label" @click="mobileOpen = false">
            <Icon :name="icon" :size="19"/><span>{{ label }}</span>
          </RouterLink>
        </section>
      </nav>
      <button class="quick-start" type="button" @click="help = true; mobileOpen = false">
        <span class="instrument art-5" aria-hidden="true"></span>
        <strong>快速入门</strong><span>了解调度流程 <Icon name="arrow" :size="14"/></span>
      </button>
      <div v-if="offlineFile" class="connection"><span class="dot offline"></span><span>离线预览</span></div>
      <button v-else class="connection" :aria-label="error ? '调度服务未连接，重新连接' : '刷新实验室列表'" :title="error ? error + ' · 点击重试' : '刷新实验室列表'" :disabled="connecting" @click="connect">
        <span class="dot" :class="{ offline: error || connecting }"></span>
        <span>{{ connecting ? '连接中' : error ? '调度服务未连接' : '已连接调度服务' }}</span>
        <Icon name="refresh" :size="15"/>
      </button>
    </aside>
    <div class="workspace" :inert="mobileOpen">
      <header class="toolbar">
        <button ref="toggle" class="icon-btn" aria-label="切换导航" aria-controls="sidebar" @click="toggleMenu"><Icon name="side" :size="20"/></button>
        <i class="v-line"></i>
        <div class="lab-picker">
          <Icon name="lab" :size="19"/>
          <strong>{{ preview ? '示例实验室' : labName || '选择实验室' }}</strong>
          <Icon v-if="!offlineFile" name="down" :size="15"/>
          <select v-if="!offlineFile" aria-label="实验室" :value="preview ? 'sample' : 'id:' + labId" @change="switchLab">
            <option v-if="!labName" :value="'id:' + labId" disabled>请选择实验室</option>
            <option v-for="lab in labs" :key="lab.lab_id" :value="'id:' + lab.lab_id">{{ lab.name }}</option>
            <option value="sample" data-action="preview">示例实验室 · 只读预览</option>
            <option v-if="!offlineFile" value="import" data-action="import">＋ {{ preview ? '退出示例并导入实例' : '导入实例' }}</option>
          </select>
        </div>
        <span v-if="offlineFile" class="preview-label">只读示例</span>
        <button v-else-if="preview" class="preview-label" @click="exitPreview" title="退出只读示例，返回真实工作区" aria-label="退出只读示例">
          只读示例 <Icon name="close" :size="12"/>
        </button>
        <div class="spacer"></div>
        <button class="icon-btn help" aria-label="使用帮助" @click="help = true"><Icon name="help" :size="21"/></button>
        <i class="v-line"></i>
        <button class="profile" :aria-label="'操作者：' + actor" @click="draft = actor; userOpen = true">
          <span class="avatar"><Icon name="user" :size="19"/></span><span>{{ actor || '设置操作者' }}</span><Icon name="down" :size="15"/>
        </button>
      </header>
      <main>
        <div v-if="error && !preview" class="error service-error" role="alert">调度服务未连接 · {{ error }}
          <button @click="connect" :disabled="connecting">重新连接</button>
        </div>
        <div v-if="error && preview && !offlineFile" class="mobile-connection">
          调度服务未连接 <button @click="connect" :disabled="connecting">重新连接</button>
        </div>
        <RouterView v-slot="{ Component, route: current }">
          <p v-if="!ready && !preview" role="status">正在获取实验室…</p>
          <ExampleReview v-else-if="preview && ['/workbench', '/versions'].includes(current.path)" :versions="current.path === '/versions'" />
          <component v-else-if="preview" :is="Component" :key="'preview:' + current.path" preview />
          <component v-else-if="(labId && !error) || ['/import', '/sim'].includes(current.path)"
            :is="Component" :key="current.path + ':' + (current.path === '/import' ? '' : labId)" />
          <Welcome v-else :path="current.path" />
        </RouterView>
      </main>
    </div>
    <ElDialog v-model="userOpen" title="设置操作者" width="400px" align-center>
      <form @submit.prevent="confirmUser">
        <label>操作者 <input v-model="draft" required maxlength="120" autocomplete="off"></label>
        <p class="muted">用于标记本次会话中的确认和决策记录。</p>
        <div class="actions"><button class="btn primary" :disabled="!draft.trim()">保存</button></div>
      </form>
    </ElDialog>
    <ElDialog v-model="help" title="快速入门" width="500px" align-center>
      <ol class="steps">
        <li><strong>导入实验室</strong><p>在「导入实例」中填写名称，选择 JSON 文件或填充仓库示例。</p></li>
        <li><strong>生成初始计划</strong><p>在工作台生成候选，查看校验结果，完成 L2 确认并提交。</p></li>
        <li><strong>处理临时变更</strong><p>遇到停机或急件，使用工作台或调度对话登记事件。L1 确认后注入，重排结果须再次经 L2 确认。</p></li>
      </ol>
      <p class="muted">示例实验室仅用于浏览，回放时间与设备状态均为演示数据。</p>
      <div class="actions">
        <RouterLink class="btn" to="/plan?preview=1" @click="help = false">查看只读示例</RouterLink>
        <RouterLink class="btn primary" to="/import" @click="help = false">导入实例</RouterLink>
      </div>
    </ElDialog>
  </div>
</template>
