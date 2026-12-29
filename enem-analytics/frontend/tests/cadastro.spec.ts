import { test, expect, type Page } from '@playwright/test';

const SYNTHETIC_RESULT = {
  codigo_inep: '00000001',
  nome_escola: 'Escola Sintetica',
  uf: 'RN',
  ultimo_ano: 2025,
};

async function mockSearch(page: Page, onSearch?: (query: string) => void) {
  await page.route('**/api/schools/search**', async (route) => {
    const url = new URL(route.request().url());
    onSearch?.(url.searchParams.get('q') ?? '');
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([SYNTHETIC_RESULT]),
    });
  });
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.clear();
  });
});

test('acesso simples a /cadastro', async ({ page }) => {
  await page.route('**/api/schools/search**', (route) => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: '[]',
  }));
  await page.goto('/cadastro');

  await expect(page.getByPlaceholder('Digite o nome da sua escola')).toBeVisible();
  await expect(page.getByRole('button', { name: /Avançar etapa/ })).toBeDisabled();
});

test('pré-preenchimento com ?escola=', async ({ page }) => {
  await mockSearch(page);
  await page.goto('/cadastro?escola=Colegio%20Sao%20Jose');

  await expect(page.getByPlaceholder('Digite o nome da sua escola')).toHaveValue(
    'Colegio Sao Jose',
  );
});

test('busca automática após debounce', async ({ page }) => {
  const queries: string[] = [];
  await mockSearch(page, (query) => queries.push(query));
  await page.goto('/cadastro?escola=Escola%20Sintetica');

  await expect(page.getByText('Escola Sintetica')).toBeVisible({ timeout: 5000 });
  expect(queries).toContain('Escola Sintetica');
});

test('botão de avanço desabilitado sem seleção', async ({ page }) => {
  await mockSearch(page);
  await page.goto('/cadastro?escola=Escola%20Sintetica');

  await expect(page.getByText('Escola Sintetica')).toBeVisible({ timeout: 5000 });
  await expect(page.getByRole('button', { name: /Avançar etapa/ })).toBeDisabled();
});

test('seleção explícita habilita a próxima etapa', async ({ page }) => {
  await mockSearch(page);
  await page.goto('/cadastro?escola=Escola%20Sintetica');

  await page.getByRole('button', { name: /Escola Sintetica/ }).click();
  await expect(page.getByRole('button', { name: /Avançar etapa/ })).toBeEnabled();
});

test('ação trocar limpa a busca', async ({ page }) => {
  await mockSearch(page);
  await page.goto('/cadastro?escola=Escola%20Sintetica');

  await page.getByRole('button', { name: /Escola Sintetica/ }).click();
  await page.getByRole('button', { name: 'trocar' }).click();

  await expect(page.getByPlaceholder('Digite o nome da sua escola')).toHaveValue('');
  await expect(page.getByText('Escola Sintetica')).toHaveCount(0);
});

test('valor com marcação HTML não cria elementos no DOM', async ({ page }) => {
  await mockSearch(page);
  const markup = '<img src=x onerror=alert(1)>';
  await page.goto(`/cadastro?escola=${encodeURIComponent(markup)}`);

  await expect(page.getByPlaceholder('Digite o nome da sua escola')).toHaveValue(markup);
  await expect(page.locator('img[src="x"]')).toHaveCount(0);
});

test('busca funciona sem autenticação inicializada', async ({ page }) => {
  const queries: string[] = [];
  await mockSearch(page, (query) => queries.push(query));
  await page.route('**/api/auth/me', (route) => route.fulfill({ status: 401, body: '{}' }));
  await page.goto('/cadastro?escola=31350664');

  await expect(page.getByText('Escola Sintetica')).toBeVisible({ timeout: 5000 });
  expect(queries).toContain('31350664');
});
