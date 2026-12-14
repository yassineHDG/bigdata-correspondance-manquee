import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const captureDir = process.env.VOLS_CAPTURE_DIR

test('vue 1 : données réelles, bandeau, niveaux, accessibilité', async ({ page }, info) => {
  await page.goto('/')
  await expect(page.getByRole('note')).toHaveText('Démonstration - flux rejoué à partir de données historiques, passagers fictifs')
  const high = page.getByRole('region', { name: 'Risque élevé' })
  await expect(high.locator('.row')).toHaveCount(7)
  await expect(high.locator('.count')).toHaveText(/1\s041 correspondances/)

  // Le premier écran contient le titre et la carte des aéroports sans défiler (1280x800).
  await expect(page.getByRole('heading', { level: 1 })).toBeInViewport()
  await expect(page.getByRole('group', { name: 'Carte des hubs de correspondance' })).toBeInViewport()
  await high.locator('.row').first().scrollIntoViewIfNeeded()

  // Tri décroissant du score affiché.
  const scores = await high.locator('.row .score strong').allTextContents()
  const values = scores.map((s) => parseInt(s, 10))
  expect(values).toEqual([...values].sort((a, b) => b - a))

  // Chaque niveau affiché a un libellé et une icône.
  for (const badge of await page.locator('.level').all()) {
    await expect(badge.locator('svg')).toHaveCount(1)
    await expect(badge).toHaveText(/Risque (élevé|moyen|faible)/)
  }

  // Zones cliquables d'au moins 44 px.
  for (const target of [page.getByLabel('Aéroport', { exact: true }), page.getByRole('tab').first(), high.locator('.row').first()]) {
    const box = await target.boundingBox()
    expect(box!.height).toBeGreaterThanOrEqual(44)
  }

  if (captureDir) await page.screenshot({ path: `${captureDir}/vue1-${info.project.name}-1280x800.png` })

  // Un clic sur une ligne ouvre la fenêtre : carte du trajet, chiffres, action visible sans défiler.
  await high.locator('.row').first().click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await expect(dialog.getByRole('img', { name: /Carte du trajet/ })).toBeVisible()
  const action = dialog.getByRole('button', { name: "Proposer à l'opérateur" })
  await expect(action).toBeInViewport()
  const actionBox = await action.boundingBox()
  expect(actionBox!.height).toBeGreaterThanOrEqual(44)
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== 'running'))
  if (captureDir) await page.screenshot({ path: `${captureDir}/vue1-carte-${info.project.name}-1280x800.png` })

  // Proposer à l'opérateur : aucune requête d'écriture.
  const writes: string[] = []
  page.on('request', (r) => { if (r.method() !== 'GET') writes.push(r.method() + ' ' + r.url()) })
  await action.click()
  await expect(page.getByRole('status').filter({ hasText: "Proposée à l'opérateur" })).toBeVisible()
  expect(writes).toEqual([])

  // axe lit les couleurs rendues : attendre la fin des animations d'entrée (opacité intermédiaire).
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== 'running'))
  const result = await new AxeBuilder({ page }).analyze()
  info.annotations.push({ type: 'axe', description: `${result.violations.length} violation(s)` })
  expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`)).toEqual([])

})

test('vue 1 : filtres par niveau et par aéroport, afficher plus', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('tab', { name: 'Risque faible' }).click()
  await expect(page.getByRole('region', { name: 'Risque élevé' })).toHaveCount(0)
  const low = page.getByRole('region', { name: 'Risque faible' })
  await expect(low.locator('.count')).toHaveText(/3\s704 correspondances/)
  await low.getByRole('button', { name: /Afficher/ }).click()
  await expect(low.locator('.row')).toHaveCount(14)
  await page.getByRole('tab', { name: 'Tous les niveaux' }).click()
  await page.getByLabel('Aéroport', { exact: true }).selectOption('ORD')
  await expect(page.getByRole('region', { name: 'Risque élevé' }).locator('.row .cell').first()).toBeVisible()
  await expect(page.locator('.row').first()).toContainText('ORD')
})
