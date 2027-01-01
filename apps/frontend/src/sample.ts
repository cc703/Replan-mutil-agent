// A self-contained illustration of one workday. No lab IDs, jobs, API or persisted session.
export const instruments = [
  { id: 'DEV-01', name: '高速离心机', art: 0 },
  { id: 'DEV-02', name: '光学显微镜', art: 1 },
  { id: 'DEV-03', name: 'PCR 扩增仪', art: 2 },
  { id: 'DEV-04', name: '恒温培养箱', art: 3 },
  { id: 'DEV-05', name: '分光光度计', art: 4 },
]
export const start = 8 * 60
export const end = 18 * 60
export const initialMinute = 10 * 60 + 35

export interface ExampleItem {
  id: string
  device: typeof instruments[number]
  name: string
  from: number
  to: number
  maintenance?: boolean
}

const rows: [number, string, number, number, boolean?][] = [
  [0, '样本预处理', 480, 545],
  [0, '血清分离', 560, 670],
  [0, '核酸提取', 720, 815],
  [0, '细胞分离', 870, 990],
  [1, '切片观察', 505, 610],
  [1, '细胞成像', 675, 800],
  [1, '荧光检测', 835, 915],
  [1, '形态分析', 945, 1065],
  [2, '基因扩增', 575, 755],
  [2, '引物验证', 790, 895],
  [2, '定量检测', 945, 1040],
  [3, '细胞培养', 480, 720],
  [3, '恒温孵育', 750, 950],
  [3, '培养观察', 985, 1080],
  [4, '浓度测定', 485, 570],
  [4, '设备维护', 600, 690, true],
  [4, '吸光度检测', 730, 850],
  [4, '光谱扫描', 915, 1030],
]
export const example: ExampleItem[] = rows.map(([index, name, from, to, maintenance], i) => ({
  id: maintenance ? 'M-01' : 'T-' + String(i + 1).padStart(3, '0'), device: instruments[index], name, from, to, maintenance,
}))
export const labels = { active: '运行中', waiting: '待开始', done: '已完成', maintenance: '维护', idle: '空闲' }
export function minuteText(value: number) {
  return String(Math.floor(value / 60)).padStart(2, '0') + ':' + String(value % 60).padStart(2, '0')
}
export function phase(item: ExampleItem, minute: number): keyof typeof labels {
  if (item.maintenance) return 'maintenance'
  return minute < item.from ? 'waiting' : minute >= item.to ? 'done' : 'active'
}
export function currentDevices(minute: number) {
  return instruments.map(device => {
    const slots = example.filter(slot => slot.device.id === device.id)
    const current = slots.find(slot => slot.from <= minute && minute < slot.to)
    const next = slots.find(slot => slot.from > minute)
    const percent = current ? Math.floor(100 * (minute - current.from) / (current.to - current.from)) : 0
    return { ...device, slots, current, next, percent,
      state: current ? phase(current, minute) : 'idle' as const }
  })
}
