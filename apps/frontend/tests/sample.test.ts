import { expect, it } from 'vitest'
import { currentDevices, example, labels, minuteText, phase, start, end } from '../src/sample'

it('示例的每个设备在相邻时间段之间不重复占用，边界状态按左闭右开显示', () => {
  for (const device of currentDevices(start)) {
    let last = start
    for (const item of device.slots) {
      expect(item.from).toBeGreaterThanOrEqual(last)
      expect(item.to).toBeGreaterThan(item.from)
      expect(item.to).toBeLessThanOrEqual(end)
      expect(currentDevices(item.from).find(d => d.id === device.id)?.current).toBe(item)
      expect(currentDevices(item.to).find(d => d.id === device.id)?.current).not.toBe(item)
      last = item.to
    }
  }
  expect(new Set(example.map(t => t.id)).size).toBe(example.length)
})

it('任务、维护窗口与回放进度区分显示', () => {
  const byTime = currentDevices(635)
  expect(minuteText(635)).toBe('10:35')
  expect(byTime.filter(d => d.state === 'active')).toHaveLength(3)
  expect(byTime[0].percent).toBe(68)
  expect(byTime[1].state).toBe('idle')
  expect(labels[phase(byTime[4].current!, 635)]).toBe('维护')
  expect(currentDevices(end).every(d => d.state === 'idle')).toBe(true)
})
