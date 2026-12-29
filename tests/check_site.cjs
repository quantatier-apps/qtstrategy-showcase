// Check the actual Pages artifact offline. No tests use credentials, a database or the Workbench runtime.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright-core');

const site = path.resolve(process.argv[2]);
const community = path.resolve(process.argv[3]);
const repository = 'https://github.com/quantatier-apps/community';
const languages = {'index.html': 'en', 'index_ZH.html': 'zh-CN'};

// Only these files belong in the public artifact. Reject source files, symlinks and stale assets.
function check_files() {
  const files = [
    'index.html', 'index_ZH.html', 'style.css', 'app.js',
    'assets/favicon.svg', 'assets/quantatier.svg', 'assets/long_report.png', 'assets/research_workflow.png'
  ];
  assert.deepEqual(fs.readdirSync(site, {recursive:true}).sort(), [...files, 'assets'].sort());
  for (const name of files) {
    const info = fs.lstatSync(path.join(site, name));
    assert.ok(info.isFile() && info.size && info.nlink === 1, 'Invalid static file: ' + name);
  }
}

// Verify each linked public document and anchor against the same input revision, not a changing network.
function check_document(address) {
  const url = new URL(address);
  const filename = decodeURIComponent(url.pathname.split('/blob/main/')[1]);
  const source = path.resolve(community, filename);
  assert.ok(source.startsWith(community + path.sep) && fs.statSync(source).isFile(), address);
  if (!url.hash) return;
  const markdown = fs.readFileSync(source, 'utf8');
  const anchor = url.hash.slice(1);
  const headings = [...markdown.matchAll(/^#{1,6} (.+)$/gm)]
    .map(match => match[1].trim().toLowerCase().replace(/[^a-z0-9_ -]/g, '').replaceAll(' ', '-'));
  assert.ok(markdown.includes('id="' + anchor + '"') || headings.includes(anchor), 'Missing anchor: ' + address);
}

// Decode both public screenshots and check the two guide destinations plus the local section links.
async function check_page(page, filename, lang) {
  await page.goto(pathToFileURL(path.join(site, filename)).href);
  assert.equal(await page.locator('html').getAttribute('lang'), lang);
  const title = await page.locator('h1').innerText();
  assert.ok(title.trim() && (lang === 'zh-CN' ? /[\u4e00-\u9fff]/ : /[A-Za-z]/).test(title), 'Missing localized title');
  const images = page.locator('figure img');
  assert.equal(await images.count(), 2);
  await images.evaluateAll(items => Promise.all(items.map(item => item.decode())));
  const links = await page.locator('a').evaluateAll(items => items.map(a => a.getAttribute('href')));
  for (const href of links) {
    if (href.startsWith(repository + '/blob/main/')) check_document(href);
    if (href.startsWith('#')) assert.equal(await page.locator(href).count(), 1, 'Missing target: ' + href);
  }
  const series = await page.locator('.directories a').evaluateAll(items => items.map(a => a.href));
  assert.equal(series.length, 2);
  assert.notEqual(series[0], series[1]);
  for (const url of series) assert.ok(url.startsWith(repository + '/discussions/'), url);
  assert.ok(links.some(link => link.endsWith('#early-access')));
  assert.ok(links.includes(repository + '/issues/new/choose'));

  // Exercise the real selector. A visible change must match the cost difference on each language page.
  const read_run = async () => page.locator('[role=tabpanel]:visible .figures b').evaluateAll(
    items => items.map(item => Number(item.textContent.replace('−', '-')))
  );
  const [fill, cost, net] = await read_run();
  await page.locator('#second').click();
  const [second_fill, second_cost, second_net] = await read_run();
  assert.ok(fill > 0 && fill === second_fill && cost > 0 && second_cost === cost * 2);
  assert.ok(Math.abs(net - second_net - cost) < 1e-8, 'Unexpected P&L change');
  await page.locator('.diagram_frame').click();
  await page.locator('dialog[open] img').evaluate(image => image.decode());
  await page.locator('.zoom').click();
  assert.equal(await page.locator('.zoom').getAttribute('aria-pressed'), 'true');
  await page.keyboard.press('Escape');
  await page.locator('.language a:not([aria-current])').click();
  await page.waitForURL(url => url.pathname.endsWith(lang === 'en' ? '/index_ZH.html' : '/index.html'));
  assert.deepEqual(await read_run(), [second_fill, second_cost, second_net]);
  console.log(filename, 'OK: images, links, zoom, language and recorded results', net, second_net);
}

// Hosted Ubuntu has Chrome. A developer may select an installed Chromium via CHROME_BIN.
async function main() {
  check_files();
  const browser = await chromium.launch(process.env.CHROME_BIN ?
    {executablePath:process.env.CHROME_BIN} : {channel:'chrome'});
  try {
    const page = await browser.newPage({offline:true, reducedMotion:'reduce'});
    page.setDefaultTimeout(6000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('requestfailed', request => errors.push(request.url()));
    for (const [filename, lang] of Object.entries(languages)) await check_page(page, filename, lang);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
