// Executar somente no laboratório sem rede, junto à saída standalone.
const { chromium, webkit, devices } = require('./playwright-core');
const assert = require('node:assert/strict');
const { schools, top, national, stats, bounds, diagnosis } = require('./data.json');
const [a, b] = schools;
const common_years = a.historico.map((x) => x.ano).filter((y) => b.historico.some((x) => x.ano === y));
const score = (s, y) => s.historico.find((x) => x.ano === y);
const comparison = {
  common_years,
  escola1: a,
  escola2: b,
  comparison: common_years.map((ano) => ({ ano, escola1: score(a, ano), escola2: score(b, ano) })),
};
const profile = { ...a, id: 'lab', email: 'lab@example.invalid', is_active: true, is_admin: true };
const base = 'http://127.0.0.1:13900';
function response(path) {
  const s = schools.find((x) => path.includes(x.codigo_inep));
  if (path === '/api/auth/me') return profile;
  if (path === '/api/stats') return stats;
  if (path.endsWith('/skills/all')) return national;
  if (path.endsWith('/filter-bounds')) return bounds;
  if (path.endsWith('/municipios')) return { municipios: [] };
  if (path.endsWith('/schools/')) return top;
  if (path.endsWith('/schools/top')) return { schools: top, total: top.length, ano: 2025 };
  if (path.endsWith('/search')) return schools;
  if (path.includes('/schools/compare/')) return comparison;
  if (path.includes('/diagnosis/compare/')) return diagnosis;
  if (!s) return;
  if (path.endsWith('/skills')) return s.report;
  if (path === '/api/diagnosis/' + s.codigo_inep) return s.diagnosis;
  if (path.endsWith('/history')) return { history: s.historico };
  if (path === '/api/schools/' + s.codigo_inep) return s;
}
// Servidor apenas no loopback do contêiner. Mantém requisições do Next e do WebKit sem interceptação.
const server = require('node:http').createServer((req, res) => {
  const path = new URL(req.url, base).pathname;
  const schoolAccount = req.headers.authorization === 'Bearer local-school';
  const json =
    path === '/api/auth/me' && schoolAccount ? { ...profile, is_admin: false } : response(path);
  res.writeHead(req.method === 'OPTIONS' ? 204 : json ? 200 : 404, {
    'access-control-allow-origin': base,
    'access-control-allow-methods': 'GET,OPTIONS',
    'access-control-allow-headers': 'authorization,content-type',
    'content-type': 'application/json',
    'cache-control': 'no-store',
  });
  res.end(JSON.stringify(json ?? { detail: 'Não incluído na amostra' }));
});
async function run(name, engine, device) {
  const browser = await engine.launch();
  const context = await browser.newContext({
    ...device,
    deviceScaleFactor: 1,
    locale: 'pt-BR',
    reducedMotion: 'reduce',
  });
  const p = await context.newPage();
  p.setDefaultTimeout(6000);
  const errors = [];
  p.on('pageerror', (e) => errors.push(e.message));
  p.on('dialog', async (d) => {
    errors.push(d.message());
    await d.dismiss();
  });
  const go = async (path) => {
    // Esperar também o prefetch que começa após hidratação, antes de descarregar a página.
    await p.waitForLoadState('networkidle', { timeout: 15000 });
    await p.goto(base + path, { waitUntil: 'domcontentloaded', timeout: 18000 });
  };
  const shot = async (id) => {
    await p.evaluate(() => document.fonts.ready);
    await p.waitForTimeout(300);
    await p.screenshot({ path: `shots/${name}-${id}.png` });
    const overflow = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    console.log(name, id, overflow, 'px excedentes');
    if (overflow > 0) errors.push(id + ' excede ' + overflow + 'px');
  };
  try {
    await go('/login');
    await p.locator('#email').waitFor();
    await shot('login');
    await go('/');
    await p.getByText(top[0].nome_escola, { exact: false }).first().waitFor({ state: 'attached' });
    await shot('vitrine');
    await go('/schools');
    await p.getByText(top[0].nome_escola, { exact: false }).first().waitFor({ state: 'attached' });
    if (device.viewport.width < 768) await p.getByText('Notas e participantes').first().click();
    await shot('ranking');
    await p.evaluate(
      (user) =>
        localStorage.setItem(
          'sb-127-auth-token',
          JSON.stringify({
            access_token: 'local',
            refresh_token: 'local',
            expires_at: Math.floor(Date.now() / 1000) + 3600,
            user,
          }),
        ),
      profile,
    );
    await go('/skills');
    await p.locator('.skill-row').first().waitFor();
    await shot('nacional');
    assert.equal(await p.locator('.skill-row').count(), 120);
    if (device.viewport.width < 768) {
      await p.getByLabel('Abrir menu').click();
      await shot('menu');
      await p.keyboard.press('Escape');
    }
    await p.getByLabel('Evidência', { exact: true }).selectOption('eligible');
    assert.equal(await p.locator('.skill-row').count(), 113);
    await p.getByLabel('Evidência', { exact: true }).selectOption('limited');
    await p.getByLabel('Buscar habilidade').fill('CN H25');
    await p.locator('.skill-row summary').click();
    await shot('revisao');
    await go('/schools/' + a.codigo_inep);
    await p.locator('#tab-habilidades').waitFor();
    await shot('escola');
    await p.locator('#tab-habilidades').click();
    await p.locator('.skill-row').first().waitFor();
    assert.equal(await p.locator('.skill-row').count(), a.report.total_skills);
    await p.getByLabel('Evidência', { exact: true }).selectOption('eligible');
    assert.equal(await p.locator('.skill-row').count(), a.report.comparable_skills);
    await p.getByLabel('Ordenar habilidades').selectOption('diff');
    await p.locator('.skill-row summary').first().click();
    await p.locator('.skill-explorer').evaluate((e) => e.scrollIntoView());
    await shot('habilidades');
    await p
      .locator('.skill-row')
      .first()
      .evaluate((e) => e.scrollIntoView({ block: 'center' }));
    await shot('detalhes');
    await p.locator('#tab-analise').click();
    await p.locator('#panel-analise').evaluate((e) => e.scrollIntoView());
    await p
      .getByText(/indicadores comparáveis\./)
      .first()
      .waitFor();
    // Não descarregar a escola durante as retentativas das três rotas indisponíveis no ensaio.
    await p.locator('#panel-analise').getByRole('button', { name: 'Tentar novamente' }).nth(2).waitFor({timeout:15000});
    await shot('analise');
    await go('/trends');
    await p.getByLabel('Ordenar tendências').selectOption('up');
    await shot('tendencias');
    await go('/compare');
    for (const [i, s] of schools.entries()) {
      await p.getByLabel('Buscar escola ' + (i + 1)).fill(s.codigo_inep);
      await p.getByRole('button', { name: new RegExp(s.codigo_inep) }).click();
    }
    const heading = p.getByText('Habilidades em comum', { exact: false });
    await heading.waitFor();
    const pairs = p.locator('section').filter({ has: heading });
    await pairs.locator('summary').first().click();
    await pairs.evaluate((e) => e.scrollIntoView());
    await shot('comparacao');
    const opened = p.waitForEvent('popup');
    await p.getByRole('button', { name: 'Exportar Relatório PDF' }).click();
    const report = await opened;
    report.setDefaultTimeout(7000);
    await report.getByText('Habilidades observadas', { exact: false }).waitFor();
    assert.match(await report.locator('body').innerText(), /95%:/);
    if (name === 'desktop')
      await report.pdf({ path: 'shots/comparacao.pdf', format: 'A4', printBackground: true });
    await report.close();
    await p.evaluate(() => {
      const key = 'sb-127-auth-token';
      const session = JSON.parse(localStorage.getItem(key));
      localStorage.setItem(key, JSON.stringify({ ...session, access_token: 'local-school' }));
    });
    await go('/schools/' + a.codigo_inep);
    await p.getByRole('link', { name: 'Minha escola' }).waitFor();
    await p.locator('#tab-habilidades').waitFor();
    await shot('conta-escola');
    await p.locator('#tab-historico').click();
    await p.locator('#panel-historico').waitFor();
    await shot('historico');
    assert.deepEqual(errors, []);
    console.log(name, 'OK');
  } catch (e) {
    console.error(name, errors, e.message, p.url(), (await p.locator('body').innerText()).slice(0, 260));
    await p.screenshot({ path: `shots/${name}-erro.png` });
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
}
(async () => {
  await new Promise((resolve) => server.listen(18000, '127.0.0.1', resolve));
  await Promise.all([
    run('desktop', chromium, { viewport: { width: 1440, height: 960 } }),
    run('android', chromium, devices['Pixel 7']),
    run('iphone', webkit, devices['iPhone 13']),
    run('tablet', webkit, devices['iPad Mini']),
    run('compacto', chromium, { ...devices['Pixel 7'], viewport: { width: 320, height: 640 } }),
  ]);
})().finally(() => server.close());
