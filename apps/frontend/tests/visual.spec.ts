import { readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'

const sample = JSON.parse(readFileSync(new URL('../../contracts/examples/replan-ok.json', import.meta.url), 'utf8'))
const candidate = sample.candidates[0]
const lab = { lab_id: 'alpha', name: '测试实验室', active_version_no: 1, pending_event_count: 0, undecided_job_id: 'first' }
const version = { version_no: 1, parent_version_no: null, status: 'ACTIVE', view: candidate.view }
const job = { job_id: 'first', status: 'SUCCEEDED', kind: 'REPLAN', base_version_no: 1, candidates: [candidate], event_ids: ['event'] }

async function mock(page: Page, overrides: Record<string, unknown> = {}) {
  const calls: string[] = []
  const routes: Record<string, unknown> = {
    '/labs': [lab], '/labs/alpha': lab, '/labs/alpha/instance': sample.instance_post,
    '/labs/alpha/jobs': [job], '/labs/alpha/events': [], '/labs/alpha/plans/1': version,
    '/labs/alpha/plans': [version], '/labs/alpha/decisions': [], ...overrides,
  }
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname.slice('/api/v1'.length)
    calls.push(route.request().method() + ' ' + path)
    if (!(path in routes)) return route.fulfill({ status: 404, json: {} })
    return route.fulfill({ json: routes[path] })
  })
  return calls
}

test('只读示例可回放、筛选和浏览，既不提交请求也不覆盖已有实验室', async ({ page }) => {
  const calls = await mock(page)
  await page.addInitScript(() => sessionStorage.setItem('p7-lab', 'alpha'))
  await page.goto('/plan?preview=1')
  await expect(page.locator('.machine')).toHaveCount(5)
  await page.getByRole('button', { name: '播放演示' }).click()
  await expect(page.locator('.play-time')).not.toHaveText('10:35')
  await page.getByRole('button', { name: '暂停回放' }).click()
  await page.getByRole('button', { name: '重置示例时间' }).click()
  await expect(page.locator('.play-time')).toHaveText('10:35')
  await page.locator('.machine').first().click()
  await expect(page.locator('.lane')).toHaveCount(1)
  await page.getByRole('button', { name: '血清分离', exact: true }).click()
  await page.getByRole('button', { name: '定位到开始时间' }).click()
  await expect(page.locator('.play-time')).toHaveText('09:20')
  await page.locator('.filter-tag').click()
  await page.getByRole('button', { name: '放大时间轴' }).click()
  await expect(page.locator('.zoom')).toHaveText('150%')
  await page.getByRole('button', { name: '全屏查看' }).click()
  await page.keyboard.press('Escape')
  await expect(page.locator('.chart.expanded')).toHaveCount(0)
  await page.getByRole('button', { name: '列表', exact: true }).click()
  await expect(page.locator('tbody tr')).toHaveCount(18)
  for (const link of ['任务管理', '资源管理', '仿真实验室', '版本与审计', '重规划工作台', '导入实例', '调度对话']) {
    await page.getByRole('link', { name: link, exact: true }).first().click()
    await expect(page.locator('h1')).toHaveText(link)
    await expect(page.locator('.preview-label')).toBeVisible()
    if (link === '任务管理') {
      await page.getByRole('searchbox').fill('血清')
      await expect(page.locator('tbody tr')).toHaveCount(1)
    }
    if (link === '导入实例') {
      await page.getByRole('button', { name: '填充仓库示例' }).click()
      await expect(page.getByLabel('实例 JSON')).not.toHaveValue('')
      await expect(page.locator('form button[type=submit]')).toHaveCount(0)
    }
  }
  await page.getByRole('button', { name: /登记设备停机/ }).click()
  await expect(page.getByRole('button', { name: '发送' })).toBeDisabled()
  await expect.poll(() => calls).toEqual(['GET /labs'])
  expect(await page.evaluate(() => sessionStorage.getItem('p7-lab'))).toBe('alpha')
  await page.getByRole('button', { name: '退出只读示例' }).click()
  await expect(page.locator('.lab-picker strong')).toHaveText(lab.name)
  await page.getByRole('button', { name: /登记设备停机/ }).click()
  await expect(page.getByRole('button', { name: '发送' })).toBeEnabled()
})

test('已连接的时间轴和确认弹窗使用合同数据，未通过校验不能确认', async ({ page }) => {
  const calls = await mock(page, {
    '/labs/alpha/confirmations': {
      level: 'L2', confirmation_id: 'preview', payload_hash: 'hash', status: 'PENDING',
      preview: { payload: {}, validation: { passed: false }, diff: candidate.diff },
    },
  })
  await page.goto('/plan')
  await expect(page.locator('.machine')).toHaveCount(0)
  await expect(page.locator('.timeline .fault').first()).toBeVisible()
  await page.locator('.live-devices button').first().click()
  await page.getByRole('button', { name: '列表', exact: true }).click()
  await expect(page.getByRole('cell', { name: 'task-a' })).toBeVisible()
  await expect(page.getByRole('cell', { name: 'urgent-a' })).toHaveCount(0)
  await page.getByRole('link', { name: '重规划工作台', exact: true }).first().click()
  await page.getByRole('radio').first().check()
  await expect(page.locator('.timeline .old').first()).toBeVisible()
  await page.getByRole('button', { name: '预览提交（L2）' }).click()
  await expect(page.getByRole('button', { name: '确认 L2' })).toBeDisabled()
  expect(calls.filter(c => c.startsWith('POST'))).toEqual(['POST /labs/alpha/confirmations'])
})

test('计划过期和服务不可用时均不显示旧的可执行方案', async ({ page }) => {
  await mock(page, { '/labs/alpha/plans/1': { ...version, status: 'NEEDS_REPLAN' } })
  await page.goto('/plan')
  await expect(page.getByText('当前事实下的计划需重规划。')).toBeVisible()
  await expect(page.locator('.timeline')).toHaveCount(0)
  await page.route('**/api/v1/labs', r => r.fulfill({ status: 503, json: {} }))
  await page.reload()
  await expect(page.locator('.service-error')).toContainText('未连接')
  await expect(page.locator('.machine')).toHaveCount(0)
  await page.getByRole('link', { name: '浏览只读示例' }).click()
  await expect(page.locator('.machine')).toHaveCount(5)
})

test('桌面与窄屏的示例导航、滚动和任务详情', async ({ page }) => {
  await page.route('**/api/v1/labs', r => r.fulfill({ status: 503, json: {} }))
  await page.goto('/plan?preview=1')
  await expect(page.locator('.machine')).toHaveCount(5)
  for (const [width, height] of [[1440, 900], [1280, 800], [768, 1024], [390, 844], [375, 812]]) {
    await page.setViewportSize({ width, height })
    await expect(page.locator('.machine').first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await page.locator('.block').first().click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toBeHidden()
  await page.getByRole('button', { name: '切换导航' }).click()
  await page.getByRole('link', { name: '仿真实验室' }).click()
  await expect(page.locator('h1')).toHaveText('仿真实验室')
  await expect(page.getByRole('navigation')).toBeHidden()
})
