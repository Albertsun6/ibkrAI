// 教程视频的录制脚本。按钮改名或搬走时这里会直接报错，那就是该更新教程了。
import { readFileSync } from 'node:fs';
import { test, cursorHighlight } from '@argo-video/cli';

const PANEL = process.env.HT_PANEL!, DOC = process.env.HT_DOC!, VERSION = process.env.HT_VERSION!;
const SCENES = JSON.parse(readFileSync(process.env.HT_SCENES!, 'utf-8').replaceAll('{VERSION}', VERSION)) as { scene: string; text: string; cap: string }[];
const DEMO_NOW = new Date('2026-12-23T15:40:00Z').getTime();   // 和 demo_panel.py 的时间一致：盘中

/* 旁白切成一句句字幕，每句不超过 24 个字；按字数分配显示时间。 */
function lines(text: string) {
  const out: string[] = [];
  for (const part of text.match(/[^，。；！？]+[，。；！？]?/g) || []) {
    const last = out[out.length - 1];
    if (last && !/[。！？]$/.test(last) && (last + part).length <= 24) out[out.length - 1] = last + part; else out.push(part);
  }
  return out;
}

test('tutorial', async ({ page, narration }) => {
  test.setTimeout(12 * 60 * 1000);
  page.setDefaultTimeout(8000);
  await page.addInitScript(({ off, ver }) => {
    const D = Date, now = D.now.bind(D);
    class S extends D { constructor(...a: any[]) { a.length ? super(...(a as [any])) : super(now() + off); } static now() { return now() + off; } }
    (globalThis as any).Date = S;
    const tag = () => {
      if (document.getElementById('ht-ver') || !document.body) return;
      const e = document.createElement('div'); e.id = 'ht-ver'; e.textContent = `合天 ${ver} 版教程 · 虚构数据`;
      e.style.cssText = 'position:fixed;right:14px;bottom:10px;z-index:2147483000;padding:4px 10px;border-radius:8px;background:rgba(20,40,40,.78);color:#fff;font:13px -apple-system,sans-serif;pointer-events:none';
      document.body.appendChild(e);
    };
    document.addEventListener('DOMContentLoaded', tag); setInterval(tag, 500);
  }, { off: DEMO_NOW - Date.now(), ver: VERSION });

  // 字幕由这边定时写进页面，换页以后也会接着显示。
  const show = (cap: string, line: string) => page.evaluate(([c, t]) => {
    let e = document.getElementById('ht-sub');
    if (!e) {
      e = document.createElement('div'); e.id = 'ht-sub'; e.append(document.createElement('small'), document.createElement('div'));
      e.style.cssText = 'position:fixed;left:50%;bottom:14px;transform:translateX(-50%);z-index:2147483000;padding:8px 20px 10px;border-radius:10px;background:rgba(18,28,28,.9);color:#fff;font:600 24px/1.35 -apple-system,"PingFang SC",sans-serif;text-align:center;white-space:nowrap;pointer-events:none';
      (e.firstChild as HTMLElement).style.cssText = 'font-size:14px;font-weight:500;color:#8fd6cf';
    }
    const box = document.querySelector('dialog[open]') || document.body;   // 弹窗会盖住外面的字幕
    if (e.parentNode !== box) box.appendChild(e);
    e.firstChild!.textContent = c; e.lastChild!.textContent = t;
  }, [cap, line]).catch(() => {});   // 正在换页时会失败，下一次再写
  const scene = async (name: string, act: () => Promise<void>) => {
    const { cap, text } = SCENES.find(s => s.scene === name)!;
    narration.mark(name);
    const start = Date.now(), total = narration.sceneDuration(name), all = lines(text), size = all.reduce((n, l) => n + l.length + 2, 0);
    let busy = false;
    const timer = setInterval(async () => {
      if (busy) return; busy = true;
      let at = (Date.now() - start) / total * size, i = 0;
      while (i < all.length - 1 && at > all[i].length + 2) at -= all[i++].length + 2;
      await show(cap, all[i].replace(/[，。；]$/, '')); busy = false;
    }, 150);
    try { await act(); await page.waitForTimeout(narration.durationFor(name)); } finally { clearInterval(timer); }
  };
  const wait = (ms: number) => page.waitForTimeout(ms);
  const cursor = () => cursorHighlight(page, { color: '#0d9488', radius: 16, pulse: true, clickRipple: true });
  const wiz = (label: string) => page.locator('.sw-foot button', { hasText: label });
  const point = async (loc: any) => { await loc.scrollIntoViewIfNeeded(); await loc.hover(); };
  const nav = (id: string) => page.locator(`#sidenav [data-nav="${id}"]`);

  await page.goto(PANEL); await page.locator('.sw-card').waitFor();     // 先热身，录制时不用等
  await page.goto(`${DOC}/title.html?v=${VERSION}`);
  await cursor();
  await narration.startRecording(page);

  await scene('intro', async () => {});
  await scene('install', async () => {
    await page.goto(`${DOC}/install.html#install`); await cursor(); await wait(2200);
    await point(page.locator('#install ~ ol li').nth(0)); await wait(3500);
    await point(page.locator('#install ~ ol li').nth(1));
  });
  await scene('allow', async () => {
    const steps = page.locator('h3:has-text("被拦下来怎么放行") + ol li');
    for (let i = 0; i < 3; i++) { await point(steps.nth(i)); await wait(2600); }
  });
  await scene('gateway', async () => {
    await page.goto(PANEL); await cursor(); await page.locator('.sw-card').waitFor(); await wait(3200);
    await wiz('开始配置').click(); await wait(2600);
    await point(page.locator('[data-sw="probe"]'));                      // 只指给人看，不真的去连
  });
  await scene('readonly', async () => { await wiz('下一步').click(); await wait(2500); await point(page.locator('.sw-shot').getByText('Read-Only API')); });
  await scene('features', async () => {
    await wiz('下一步').click(); await wait(700); await wiz('下一步').click(); await wait(2200);
    await point(page.locator('.sw-body').getByText('新闻', { exact: true }).first()); await wait(2600);
    await point(page.locator('.sw-body').getByText('AI 助手', { exact: true }).first());
  });
  await scene('positions', async () => {
    await wiz('稍后再配').click(); await page.locator('#books-tb tr[data-symbol="MSFT"]').waitFor(); await wait(2500);
    await point(page.getByText('净值', { exact: true }).first()); await wait(3200);
    await point(page.locator('#books-tb tr[data-symbol="AAPL"] td').nth(1)); await wait(2800);
    await point(page.locator('#account-badge'));
  });
  await scene('stock', async () => {
    const td = page.locator('#books-tb tr[data-symbol="MSFT"] td[data-k="name"]').first();
    await td.click(); await wait(3600); await td.dblclick(); await wait(1200);
    await page.getByText('日 K', { exact: true }).first().click(); await wait(1500);
    await page.mouse.move(700, 420, { steps: 25 });
  });
  await scene('order', async () => {
    await page.locator('.insp-mbtn:visible', { hasText: '交易' }).first().click(); await wait(1500);
    await point(page.locator('.tbuy:visible').first()); await wait(1500);
    const qty = page.locator('input.num[data-f="qty"]:visible').first(); await qty.click(); await qty.fill(''); await qty.pressSequentially('10', { delay: 200 }); await wait(1500);
    await point(page.locator('.otsub:visible').first());
  });
  await scene('confirm', async () => {
    await page.locator('.otsub:visible').first().click(); const ok = page.getByRole('button', { name: '确认买入' }); await ok.waitFor(); await wait(5500);
    await point(ok);                                                     // 停在这里，不点
  });
  await scene('orders', async () => {
    await page.getByRole('button', { name: '取消', exact: true }).first().click(); await wait(500);
    await nav('orders').click(); await wait(2200);
    await point(page.getByRole('button', { name: '改价' }).first()); await wait(1800);
    await point(page.getByText('成交明细').first());
  });
  await scene('report', async () => {
    await nav('overview').click(); await wait(1500);
    await page.locator('#page-returns').getByRole('button', { name: '全部', exact: true }).first().click(); await wait(3500);
    await page.locator('#page-returns tr', { hasText: '长期国债' }).first().click(); await wait(500);
    await page.getByRole('button', { name: '返回报告' }).waitFor();
  });
  await scene('daily', async () => {
    await page.getByRole('button', { name: '返回报告' }).click(); await wait(600);
    await page.locator('#page-returns [data-lg-tab] >> text=按日').first().click(); await wait(4500);
    await point(page.locator('#page-returns').getByText('导出 HTML').first());
  });
  await scene('settings', async () => {
    await nav('reports').click(); await wait(1500);
    await point(page.locator('#fly-reports').getByText('功能', { exact: true })); await wait(2500);
    await point(page.locator('#fly-reports').getByText('首次配置向导')); await wait(2500);
    await page.goto(`${DOC}/install.html#upgrade`); await cursor();
  });
  await scene('feedback', async () => {
    await page.goto(PANEL); await cursor(); await page.locator('.sw-foot, #books-tb tr').first().waitFor();
    if (await wiz('稍后再配').count()) { await wiz('稍后再配').click(); await wait(500); }
    await point(page.locator('#fb-open')); await wait(1200); await page.locator('#fb-open').click(); await wait(2000);
    await point(page.locator('#fb-go'));                                 // 不点，免得真的打开提交页
  });
});
