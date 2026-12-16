import { test, expect } from '@playwright/test'

test.describe('Multiagentes Frontend E2E', () => {
  test('sem login, a página inicial leva à tela de login', async ({ page }) => {
    await page.goto('/')

    await expect(page).toHaveURL(/\/login/)
    await expect(page).toHaveTitle(/Multiagentes/i)
    await expect(page.locator('input[name="email"]')).toBeVisible()
    await expect(page.locator('input[name="password"]')).toBeVisible()
    await expect(page.locator('button[type="submit"]')).toBeVisible()
  })
})
