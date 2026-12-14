import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const captureDir = process.env.VOLS_CAPTURE_DIR

test('vue 3 : aéroports, niveaux, estimations, lien vers la liste filtrée', async ({ page }, info) => {
  const writes: string[] = []
  page.on('request', (request) => request.method() !== 'GET' && writes.push(request.method()))
  await page.goto('/')
  await page.getByRole('link', { name: 'Aéroports', exact: true }).click()
  await expect(page).toHaveURL(/#\/aeroports$/)
  await expect(page.getByRole('note')).toContainText('passagers fictifs')
  await expect(page.getByRole('link', { name: 'Aéroports', exact: true })).toHaveAttribute('aria-current', 'page')
  await expect(page.getByText(/estimations du modèle, pas des retards constatés/)).toBeVisible()

  const rows = page.locator('.hub-row')
  await expect(rows).toHaveCount(7)
  // Trié par part estimée décroissante.
  const rates = (await rows.locator('.hub-figures dd:first-child').allTextContents()).map((t) => parseFloat(t.replace(/\s/g, '').replace(',', '.')))
  expect(rates).toEqual([...rates].sort((a, b) => b - a))
  // Chaque ligne porte les trois niveaux par libellé, pas par la couleur seule.
  for (const label of ['Risque élevé', 'Risque moyen', 'Risque faible']) await expect(rows.first().getByText(label, { exact: true })).toBeVisible()
  await expect(page.getByText(/rebook/i)).toHaveCount(0)

  // axe lit les couleurs rendues : attendre la fin des animations d'entrée (opacité intermédiaire).
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== 'running'))
  const result = await new AxeBuilder({ page }).analyze()
  expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`)).toEqual([])
  if (captureDir) await page.screenshot({ path: `${captureDir}/vue3-${info.project.name}-1280x800.png`, fullPage: true })

  await page.getByRole('button', { name: /Afficher \d+ de plus/ }).click()
  expect(await rows.count()).toBeGreaterThan(7)

  const code = (await rows.first().locator('.hub-code strong').textContent()) ?? ''
  await rows.first().getByRole('link', { name: /Voir les correspondances/ }).click()
  await expect(page).toHaveURL(new RegExp(`#/\\?hub=${code}$`))
  await expect(page.getByLabel('Aéroport', { exact: true })).toHaveValue(code)
  await expect(page.getByRole('region', { name: 'Risque élevé' })).toBeVisible()
  expect(writes).toEqual([])
})
