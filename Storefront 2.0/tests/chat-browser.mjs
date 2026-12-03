// Read-only UI checks. Start the local Next.js application before running this file.
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { resolve, sep } from 'node:path';
import { chromium, expect } from '@playwright/test';
const base = process.env.CHAT_TEST_ORIGIN || 'http://127.0.0.1:3000';
const target = new URL(base);
assert.ok(['127.0.0.1', 'localhost'].includes(target.hostname) && target.protocol === 'http:', 'Local browser target required');
const output = process.env.CHAT_TEST_OUTPUT
  ? pathToFileURL(resolve(process.env.CHAT_TEST_OUTPUT) + sep)
  : new URL('../../test-results/catalog-chat-ui/', import.meta.url);
mkdirSync(output, { recursive: true });
const executablePath = ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Google/Chrome/Application/chrome.exe'].find(existsSync);
const browser = await chromium.launch({ headless: true, chromiumSandbox: true, ...(executablePath ? { executablePath } : {}) });
const checks = [], errors = [];
try {
  for (const viewport of [{ width: 1440, height: 1000 }, { width: 390, height: 844 }, { width: 320, height: 568 }, { width: 812, height: 375 }]) {
    const context = await browser.newContext({ viewport, reducedMotion: 'reduce', isMobile: viewport.width < 600, hasTouch: viewport.width < 600 });
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push({ message: message.text(), location: message.location() }); });
    page.on('response', response => { if (response.status() >= 400) console.error(`HTTP ${response.status()}: ${response.url()}`); });
    const writes = [];
    page.on('request', request => { if (!['GET', 'HEAD'].includes(request.method())) writes.push(request.url()); });
    await page.goto(base + '/products');
    await page.getByRole('button', { name: 'Open Ask Iraseth', exact: true }).click();
    const panel = page.getByRole('dialog', { name: 'Ask Iraseth', exact: true });
    const input = panel.getByRole('textbox', { name: 'Your message', exact: true });
    const send = panel.getByRole('button', { name: 'Send', exact: true });
    const visitors = panel.locator('.from-visitor .chat-bubble p');
    const lastReply = () => panel.locator('.from-assistant .chat-bubble').last();
    await expect(panel).toBeVisible();
    await expect(input).toBeFocused();
    await expect(panel.locator('.chat-top')).toHaveText(/^\s*Ask Iraseth\s*×\s*$/);
    await expect(panel.locator('.chat-bubble p')).toHaveText('Hi there! 👋 Welcome to Iraseth Pharma. How can I help you today?');
    await expect(panel).not.toContainText(/FAQ|Automated FAQ assistant|COMMON QUESTIONS|Instant preset answers only|Iraseth Help/);
    await expect(panel.getByRole('log', { name: 'Conversation' })).toBeVisible();
    await expect(panel.locator('.chat-suggestions button')).toHaveCount(4);
    await page.screenshot({ path: fileURLToPath(new URL(`welcome-${viewport.width}x${viewport.height}.png`, output)), animations: 'disabled' });
    await expect(send).toBeDisabled();
    await input.fill('   '); await input.press('Enter'); await expect(visitors).toHaveCount(0);
    await panel.getByRole('button', { name: 'Explore products', exact: true }).click();
    await expect(visitors).toHaveText('Explore products');
    await expect(lastReply().getByRole('link')).toHaveAttribute('href', '/products');
    await panel.getByRole('button', { name: 'How do I place an order?', exact: true }).click();
    await expect(lastReply()).toContainText('submit a quotation request');
    await expect(lastReply()).toContainText('does not reserve stock');
    await panel.getByRole('button', { name: 'Contact the team', exact: true }).click();
    await expect(lastReply()).toContainText('does not send a message to the team');
    await input.fill('Track my order'); await input.press('Enter');
    await expect(lastReply()).toContainText('cannot access orders');
    await expect(lastReply().getByRole('link')).toHaveAttribute('href', '/track-order');
    await input.fill('Unverified topic'); await input.press('Shift+Enter'); await input.press('x');
    await expect(input).toHaveValue('Unverified topic\nx');
    await send.click(); await expect(visitors.last()).toHaveText('Unverified topic\nx');
    await expect(lastReply()).toContainText('don’t have a verified answer');
    await expect(lastReply().getByRole('link')).toHaveAttribute('href', '/contact');
    const count = await visitors.count();
    await input.fill('Double submission');
    await panel.locator('form').evaluate(form => { form.requestSubmit(); form.requestSubmit(); });
    await expect(visitors).toHaveCount(count + 1);
    await input.fill('<script>window.chatUnsafe=true</script>'); await input.press('Enter');
    await expect(visitors.last()).toHaveText('<script>window.chatUnsafe=true</script>');
    assert.equal(await page.evaluate(() => window.chatUnsafe), undefined);
    for (let i = 0; i < 10; i++) { await input.fill(`Unverified topic ${i}`); await input.press('Enter'); }
    const geometry = await panel.evaluate(element => {
      const log = element.querySelector('.chat-transcript'), compose = element.querySelector('.chat-compose');
      const box = element.getBoundingClientRect(), composer = compose.getBoundingClientRect();
      const visitor = element.querySelector('.from-visitor .chat-bubble'), assistant = element.querySelector('.from-assistant .chat-bubble');
      return { bottomGap: log.scrollHeight - log.scrollTop - log.clientHeight, panel: { x: box.x, y: box.y, right: box.right, bottom: box.bottom },
        composer: { y: composer.y, bottom: composer.bottom }, overflow: document.documentElement.scrollWidth > innerWidth,
        visitor: getComputedStyle(visitor).backgroundColor, assistant: getComputedStyle(assistant).backgroundColor,
        controls: [...element.querySelectorAll('button, textarea')].every(node => node.getBoundingClientRect().right <= box.right) };
    });
    assert.ok(geometry.bottomGap < 4, 'Automatically follows newest message');
    assert.ok(geometry.panel.x >= 0 && geometry.panel.y >= 0 && geometry.panel.right <= viewport.width && geometry.panel.bottom <= viewport.height);
    assert.ok(geometry.composer.y > geometry.panel.y && geometry.composer.bottom <= geometry.panel.bottom);
    assert.equal(geometry.overflow, false); assert.equal(geometry.controls, true);
    assert.equal(geometry.visitor, 'rgb(20, 97, 195)'); assert.equal(geometry.assistant, 'rgb(232, 241, 255)');
    await page.screenshot({ path: fileURLToPath(new URL(`chat-${viewport.width}x${viewport.height}.png`, output)), animations: 'disabled' });
    const messageCount = await visitors.count();
    await panel.getByRole('button', { name: 'Close conversation', exact: true }).click();
    await expect(panel).toHaveCount(0);
    const launcher = page.getByRole('button', { name: 'Open Ask Iraseth', exact: true });
    await expect(launcher).toBeFocused(); await launcher.press('Enter'); await expect(visitors).toHaveCount(messageCount);
    await input.press('Escape'); await expect(panel).toHaveCount(0);
    await launcher.click(); await expect(visitors).toHaveCount(messageCount);
    assert.deepEqual(writes, [], 'Guidance conversation performs no network writes');
    checks.push({ viewport, status: 'passed', messages: messageCount, geometry });
    await context.close();
  }
  assert.deepEqual(errors, []);
  console.log('Chat browser checks passed: desktop, narrow mobile and landscape; messages/chips, Enter/multiline, duplicates, safe fallback, scrolling, keyboard focus, reopen and no overflow or network writes.');
} catch (error) {
  errors.push(error.message); throw error;
} finally {
  writeFileSync(new URL('results.json', output), JSON.stringify({ checks, errors }, null, 2));
  await browser.close();
}
