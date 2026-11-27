import { expect, test } from '@playwright/test';

test('landing page renders the hero, sandbox, and pricing tiers', async ({ page }) => {
  await page.goto('/welcome');

  await expect(
    page.getByText('The Runtime Sentinel for Autonomous AI Agents'),
  ).toBeVisible();
  await expect(page.getByText('Watch Guardians Neutralize Hostile Payloads')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Developer', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Pro', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Enterprise', exact: true })).toBeVisible();
});

test('the payload inspector switches scenarios and shows the sanitized output', async ({
  page,
}) => {
  await page.goto('/welcome');

  await page.getByRole('button', { name: 'Card & Phone Leak in Email' }).click();
  await expect(page.getByText('[REDACTED_CARD]').first()).toBeVisible();
  await expect(page.getByText('[REDACTED_PHONE]').first()).toBeVisible();

  await page.getByRole('button', { name: 'Rogue Bulk Database Delete' }).click();
  await expect(page.getByText('dry_run').first()).toBeVisible();
});

test('the login page toggles between sign in and sign up', async ({ page }) => {
  await page.goto('/login');

  await expect(page.getByText('Guardians AI')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Sign In' })).toBeVisible();

  await page.getByRole('button', { name: 'Sign Up' }).click();
  await expect(page.getByRole('button', { name: 'Create Account' })).toBeVisible();
});
