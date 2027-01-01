<script setup lang="ts">
import Icon from '../components/icon.vue'
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { errorText, request } from '../api'
import { parseObject, refreshLabs, selectLab } from '../state'
import type { Lab } from '../types'
import exampleInstance from '../../../contracts/examples/instance.json?raw'

const props = defineProps<{ preview?: boolean }>()
const offline = location.protocol === 'file:'
const name = ref('')
const json = ref('')
const fileName = ref('')
const hovering = ref(false)
const busy = ref(false)
const error = ref('')
const router = useRouter()

async function loadFile(file: File | undefined) {
  if (!file) return
  try {
    if (file.size > 8 * 1024 * 1024) throw new Error('文件超过 8 MiB。')
    json.value = await file.text()
    fileName.value = file.name
    error.value = ''
  } catch (cause) { error.value = errorText(cause) }
}
function readFile(event: Event) {
  void loadFile((event.target as HTMLInputElement).files?.[0])
}
function dropFile(event: DragEvent) {
  hovering.value = false
  void loadFile(event.dataTransfer?.files[0])
}
async function submit() {
  if (props.preview || offline || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const lab = await request<Lab>('/labs', { name: name.value.trim(), instance: parseObject(json.value) })
    selectLab(lab.lab_id)
    await refreshLabs()
    await router.push('/workbench')
  } catch (cause) { error.value = errorText(cause) }
  finally { busy.value = false }
}
</script>
<template>
  <div class="page-head"><h1>导入实例</h1><p>用一份完整的 JSON 文件创建实验室，导入后可在工作台生成初始计划。</p></div>
  <form class="panel import-form" @submit.prevent="submit">
    <div class="import-grid">
      <section>
        <h2>实验室信息</h2>
        <label>实验室名称 <input v-model="name" required maxlength="120" placeholder="例如，材料分析实验室"></label>
        <div class="import-drop" :class="{ hovering }" @dragover.prevent="hovering = true" @dragleave="hovering = false" @drop.prevent="dropFile">
          <span class="import-drop-icon" aria-hidden="true"><Icon name="upload" :size="24"/></span>
          <strong>{{ fileName || '拖放 JSON 文件到这里' }}</strong>
          <span class="muted">单个文件最大 8 MiB</span>
          <label class="import-file btn">选择 JSON 文件 <input type="file" accept=".json,application/json" @change="readFile"></label>
        </div>
        <p class="muted import-hint">也可以直接粘贴实例内容，或试用仓库中的最小示例。</p>
      </section>
      <section>
        <div class="import-editor-heading">
          <h2>实例内容</h2>
          <button type="button" class="text-action" @click="json = exampleInstance; fileName = ''; error = ''">填充仓库示例</button>
        </div>
        <label>实例 JSON <textarea v-model="json" class="code" rows="13" required spellcheck="false" placeholder="在这里粘贴或编辑 JSON 对象"></textarea></label>
      </section>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div class="send-row">
      <span class="muted">{{ preview ? '只读示例中不会创建实验室。' : '点击导入后才会创建实验室。' }}</span>
      <RouterLink v-if="preview && !offline" class="btn primary" to="/import">退出示例，前往导入</RouterLink>
      <ElButton v-else native-type="submit" type="primary" :loading="busy" :disabled="offline">导入实例</ElButton>
    </div>
  </form>
</template>
