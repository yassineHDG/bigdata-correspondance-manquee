import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

const captureDir = process.env.VOLS_CAPTURE_DIR

test('vue 2 : détail, valeurs, importance globale, suggestions non vérifiées', async ({ page }, info) => {
  await page.goto('/')
  await page.locator('.row').first().click()
  await page.getByRole('link', { name: 'Voir le détail' }).click()
  await expect(page).toHaveURL(/#\/connexion\//)
  await expect(page.getByRole('note')).toContainText('passagers fictifs')
  await expect(page.getByRole('heading', { level: 1 })).toContainText('puis')

  // Valeurs à l'instant de décision : 5 groupes, étiquetés comme valeurs et non comme contributions.
  const factors = page.getByRole('region', { name: "Valeurs à l'instant de décision" })
  await expect(factors).toContainText('Ce ne sont pas des contributions du modèle')
  await expect(factors.locator('.group-title')).toHaveCount(5)

  // Importance globale : la somme des familles vaut 100 %.
  const shares = await page.locator('.bars strong').allTextContents()
  expect(shares).toHaveLength(5)
  expect(Math.round(shares.reduce((sum, s) => sum + parseFloat(s.replace(',', '.').replace(/\s/g, '')), 0))).toBe(100)

  // Suggestions : chaque ligne porte la mention, au plus 7 lignes, jamais « Rebooker ».
  const alts = page.locator('.alts li')
  const count = await alts.count()
  expect(count).toBeGreaterThan(0)
  expect(count).toBeLessThanOrEqual(7)
  await expect(page.locator('.alts em')).toHaveText(Array(count).fill('disponibilité non vérifiée'))
  await expect(page.getByText(/rebook/i)).toHaveCount(0)
  await expect(page.getByRole('button', { name: "Proposer à l'opérateur" })).toBeVisible()

  // axe lit les couleurs rendues : attendre la fin des animations d'entrée (opacité intermédiaire).
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState !== 'running'))
  const result = await new AxeBuilder({ page }).analyze()
  expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(' | ')}`)).toEqual([])

  if (captureDir) await page.screenshot({ path: `${captureDir}/vue2-${info.project.name}-1280x800.png`, fullPage: true })

  // Le bouton Retour du navigateur ramène à la liste.
  await page.goBack()
  await expect(page.getByRole('region', { name: 'Risque élevé' })).toBeVisible()
})
