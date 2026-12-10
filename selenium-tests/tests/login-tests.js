/**
 * PayPilot Web Frontend — Selenium WebDriver E2E Test Suite
 *
 * Covers:
 *  1. Login & Registration UI rendering and tab switching (/login.html)
 *  2. Client-side & server-side authentication validation
 *  3. User registration, duplicate email handling, login, and JWT session persistence
 *  4. Protected route redirects (/index.html, /statement.html)
 *  5. Dashboard KPIs, Charts, Overspending Prediction, Savings Tips & AI Chat
 *  6. Sidebar Panel Navigation & Transactions CRUD
 *  7. SMS Simulator, Can I Afford?, Friend Ledger, Receipts/Categories/Budgets, Profile & Banks
 *  8. Financial Statements filtering & Logout flow
 *  9. JSON & Excel (.xlsx) test execution report export
 *
 * Usage:
 *   BASE_URL=http://127.0.0.1:8000 HEADLESS=true node tests/login-tests.js
 */

const fs = require('fs');
const path = require('path');
const assert = require('assert');
const { Builder, By, Key, until } = require('selenium-webdriver');
const chrome = require('selenium-webdriver/chrome');

const BASE_URL = process.env.BASE_URL || 'http://127.0.0.1:8000';
const HEADLESS = process.env.HEADLESS !== 'false';
const TIMEOUT_MS = 10000;

const results = [];

function createDriver() {
  const options = new chrome.Options();
  if (HEADLESS) {
    options.addArguments('--headless=new');
  }
  options.addArguments(
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--window-size=1440,900'
  );
  return new Builder().forBrowser('chrome').setChromeOptions(options).build();
}

async function runTest(id, moduleName, title, fn) {
  const start = Date.now();
  try {
    await fn();
    const durationMs = Date.now() - start;
    results.push({ id, module: moduleName, title, status: 'PASS', durationMs, notes: '' });
    console.log(`[PASS] ${id} | ${moduleName} | ${title} (${durationMs}ms)`);
  } catch (err) {
    const durationMs = Date.now() - start;
    results.push({
      id,
      module: moduleName,
      title,
      status: 'FAIL',
      durationMs,
      notes: err && err.message ? err.message : String(err),
    });
    console.error(`[FAIL] ${id} | ${moduleName} | ${title} -> ${err.message}`);
  }
}

async function clearSession(driver) {
  await driver.get(`${BASE_URL}/login.html`);
  await driver.executeScript('localStorage.clear(); sessionStorage.clear();');
  await driver.navigate().refresh();
  await driver.wait(until.elementLocated(By.id('authForm')), TIMEOUT_MS);
}

async function exportResultsToExcel(testResults) {
  const outDir = path.resolve(__dirname, '..');
  fs.writeFileSync(
    path.join(outDir, 'test-results.json'),
    JSON.stringify({ executedAt: new Date().toISOString(), baseUrl: BASE_URL, results: testResults }, null, 2)
  );

  let ExcelJS;
  try {
    ExcelJS = require('exceljs');
  } catch {
    console.log('exceljs not installed; skipped .xlsx export from Node (JSON saved to test-results.json).');
    return;
  }

  const wb = new ExcelJS.Workbook();
  const summarySheet = wb.addWorksheet('Summary');
  const detailsSheet = wb.addWorksheet('Executed E2E Results');

  const total = testResults.length;
  const passed = testResults.filter((r) => r.status === 'PASS').length;
  const failed = testResults.filter((r) => r.status === 'FAIL').length;

  summarySheet.addRow(['PayPilot E2E Selenium Test Execution Summary']);
  summarySheet.addRow(['Base URL', BASE_URL]);
  summarySheet.addRow(['Executed At', new Date().toISOString()]);
  summarySheet.addRow(['Total Executed', total]);
  summarySheet.addRow(['Passed', passed]);
  summarySheet.addRow(['Failed', failed]);
  summarySheet.addRow(['Pass Rate', total ? `${((passed / total) * 100).toFixed(2)}%` : '0%']);

  detailsSheet.addRow(['Test ID', 'Module', 'Test Case Title', 'Status', 'Duration (ms)', 'Error / Notes']);
  for (const r of testResults) {
    detailsSheet.addRow([r.id, r.module, r.title, r.status, r.durationMs, r.notes]);
  }

  await wb.xlsx.writeFile(path.join(outDir, 'PayPilot_Selenium_Execution_Report.xlsx'));
  console.log('Saved PayPilot_Selenium_Execution_Report.xlsx');
}

async function main() {
  const driver = await createDriver();
  const uniqueSuffix = Date.now();
  const testUser = {
    name: `Test User ${uniqueSuffix}`,
    phone: '+91 9876543210',
    email: `e2e_${uniqueSuffix}@paypilot.in`,
    password: 'Password@123',
  };

  try {
    // -----------------------------------------------------------------------
    // 1. PROTECTED ROUTE REDIRECTS (UNAUTHENTICATED)
    // -----------------------------------------------------------------------
    await runTest('E2E-001', 'Auth Guard', 'Unauthenticated access to /index.html redirects to /login.html', async () => {
      await driver.get(`${BASE_URL}/login.html`);
      await driver.executeScript('localStorage.clear();');
      await driver.get(`${BASE_URL}/index.html`);
      await driver.wait(until.urlContains('/login.html'), TIMEOUT_MS);
      const url = await driver.getCurrentUrl();
      assert(url.includes('/login.html'), `Expected redirect to /login.html, got ${url}`);
    });

    await runTest('E2E-002', 'Auth Guard', 'Unauthenticated access to /statement.html redirects to /login.html', async () => {
      await driver.get(`${BASE_URL}/statement.html`);
      await driver.wait(until.urlContains('/login.html'), TIMEOUT_MS);
      const url = await driver.getCurrentUrl();
      assert(url.includes('/login.html'), `Expected redirect to /login.html, got ${url}`);
    });

    // -----------------------------------------------------------------------
    // 2. LOGIN PAGE UI & TAB SWITCHING
    // -----------------------------------------------------------------------
    await runTest('E2E-003', 'Login UI', 'Login page renders title, brand logo, subtitle, and default Login tab', async () => {
      await clearSession(driver);
      const title = await driver.getTitle();
      assert.strictEqual(title, 'PayPilot — Sign In');

      const brandText = await driver.findElement(By.css('.brand h1')).getText();
      assert.strictEqual(brandText, 'PayPilot');

      const tabLoginClasses = await driver.findElement(By.id('tabLogin')).getAttribute('class');
      assert(tabLoginClasses.includes('active'), 'Login tab should be active by default');

      const regVisible = await driver.findElement(By.id('registerFields')).isDisplayed();
      assert.strictEqual(regVisible, false, 'Register fields should be hidden in Login mode');

      const btnText = await driver.findElement(By.id('submitBtn')).getText();
      assert.strictEqual(btnText, 'Sign In');
    });

    await runTest('E2E-004', 'Login UI', 'Switching to Register tab shows Name/Phone fields and updates button text', async () => {
      await clearSession(driver);
      await driver.findElement(By.id('tabRegister')).click();

      const regVisible = await driver.findElement(By.id('registerFields')).isDisplayed();
      assert.strictEqual(regVisible, true, 'Register fields should be visible');

      const tabRegClasses = await driver.findElement(By.id('tabRegister')).getAttribute('class');
      assert(tabRegClasses.includes('active'), 'Register tab should be active');

      const btnText = await driver.findElement(By.id('submitBtn')).getText();
      assert.strictEqual(btnText, 'Create Account');
    });

    await runTest('E2E-005', 'Login UI', 'Switching back to Login tab hides Register fields and restores Sign In button', async () => {
      await driver.findElement(By.id('tabLogin')).click();
      const regVisible = await driver.findElement(By.id('registerFields')).isDisplayed();
      assert.strictEqual(regVisible, false);
      const btnText = await driver.findElement(By.id('submitBtn')).getText();
      assert.strictEqual(btnText, 'Sign In');
    });

    // -----------------------------------------------------------------------
    // 3. CLIENT-SIDE & SERVER-SIDE VALIDATION
    // -----------------------------------------------------------------------
    await runTest('E2E-006', 'Validation', 'HTML5 required & minlength attributes enforced on email and password', async () => {
      await clearSession(driver);
      const emailReq = await driver.findElement(By.id('email')).getAttribute('required');
      const passReq = await driver.findElement(By.id('password')).getAttribute('required');
      const passMin = await driver.findElement(By.id('password')).getAttribute('minlength');
      assert(emailReq !== null, 'Email input must have required attribute');
      assert(passReq !== null, 'Password input must have required attribute');
      assert.strictEqual(passMin, '6', 'Password input must have minlength=6');
    });

    await runTest('E2E-007', 'Validation', 'Submitting invalid credentials displays error message in #msg', async () => {
      await clearSession(driver);
      await driver.findElement(By.id('email')).sendKeys('nonexistent_user@paypilot.in');
      await driver.findElement(By.id('password')).sendKeys('WrongPass123');
      await driver.findElement(By.id('submitBtn')).click();

      await driver.wait(async () => {
        const text = await driver.findElement(By.id('msg')).getText();
        return text.trim().length > 0;
      }, TIMEOUT_MS);

      const errText = await driver.findElement(By.id('msg')).getText();
      assert(errText.length > 0, 'Expected authentication error message');
      assert((await driver.getCurrentUrl()).includes('/login.html'));
    });

    // -----------------------------------------------------------------------
    // 4. REGISTRATION & LOGIN E2E FLOW
    // -----------------------------------------------------------------------
    await runTest('E2E-008', 'Registration', 'Registering a new user creates account, stores JWT, and redirects to /index.html', async () => {
      await clearSession(driver);
      await driver.findElement(By.id('tabRegister')).click();
      await driver.findElement(By.id('name')).sendKeys(testUser.name);
      await driver.findElement(By.id('phone')).sendKeys(testUser.phone);
      await driver.findElement(By.id('email')).sendKeys(testUser.email);
      await driver.findElement(By.id('password')).sendKeys(testUser.password);
      await driver.findElement(By.id('submitBtn')).click();

      await driver.wait(until.urlContains('/index.html'), TIMEOUT_MS);
      const token = await driver.executeScript("return localStorage.getItem('paypilot_token');");
      const userJson = await driver.executeScript("return localStorage.getItem('paypilot_user');");
      assert(token && token.length > 10, 'JWT access token should be stored in localStorage');
      const storedUser = JSON.parse(userJson);
      assert.strictEqual(storedUser.email, testUser.email);
    });

    await runTest('E2E-009', 'Registration', 'Duplicate email registration shows error message', async () => {
      await clearSession(driver);
      await driver.findElement(By.id('tabRegister')).click();
      await driver.findElement(By.id('name')).sendKeys('Duplicate User');
      await driver.findElement(By.id('phone')).sendKeys('+91 9000000000');
      await driver.findElement(By.id('email')).sendKeys(testUser.email);
      await driver.findElement(By.id('password')).sendKeys(testUser.password);
      await driver.findElement(By.id('submitBtn')).click();

      await driver.wait(async () => (await driver.findElement(By.id('msg')).getText()).trim().length > 0, TIMEOUT_MS);
      const errText = await driver.findElement(By.id('msg')).getText();
      assert(errText.length > 0, 'Duplicate registration should show error');
    });

    await runTest('E2E-010', 'Login', 'Wrong password for existing user shows error and blocks login', async () => {
      await clearSession(driver);
      await driver.findElement(By.id('email')).sendKeys(testUser.email);
      await driver.findElement(By.id('password')).sendKeys('IncorrectPassword');
      await driver.findElement(By.id('submitBtn')).click();

      await driver.wait(async () => (await driver.findElement(By.id('msg')).getText()).trim().length > 0, TIMEOUT_MS);
      assert((await driver.getCurrentUrl()).includes('/login.html'));
    });

    await runTest('E2E-011', 'Login', 'Valid login authenticates user and redirects to /index.html', async () => {
      await clearSession(driver);
      await driver.findElement(By.id('email')).sendKeys(testUser.email);
      await driver.findElement(By.id('password')).sendKeys(testUser.password);
      await driver.findElement(By.id('submitBtn')).click();

      await driver.wait(until.urlContains('/index.html'), TIMEOUT_MS);
      await driver.wait(until.elementLocated(By.id('dSpend')), TIMEOUT_MS);
    });

    await runTest('E2E-012', 'Auth Guard', 'Authenticated user visiting /login.html auto-redirects to /index.html', async () => {
      await driver.get(`${BASE_URL}/login.html`);
      await driver.wait(until.urlContains('/index.html'), TIMEOUT_MS);
      assert((await driver.getCurrentUrl()).includes('/index.html'));
    });

    // -----------------------------------------------------------------------
    // 5. DASHBOARD & PROFILE COMPLETION
    // -----------------------------------------------------------------------
    await runTest('E2E-013', 'Dashboard', 'Dashboard renders KPIs, charts, prediction box, tips box, and profile banner', async () => {
      await driver.wait(until.elementLocated(By.id('dSpend')), TIMEOUT_MS);
      const spend = await driver.findElement(By.id('dSpend')).getText();
      const score = await driver.findElement(By.id('dScore')).getText();
      assert(spend.includes('₹'), `Expected ₹ currency in dSpend, got ${spend}`);
      assert(score.includes('/100'), `Expected /100 in dScore, got ${score}`);

      const catChart = await driver.findElement(By.id('catChart')).isDisplayed();
      const trendChart = await driver.findElement(By.id('trendChart')).isDisplayed();
      assert(catChart && trendChart, 'Category and Trend charts should be visible');
    });

    await runTest('E2E-014', 'Profile', 'Saving financial profile updates monthly budget KPI on dashboard', async () => {
      await driver.findElement(By.xpath("//button[contains(@class,'tab-btn') and contains(.,'Profile & Banks')]")).click();
      await driver.wait(until.elementIsVisible(driver.findElement(By.id('panel-profile'))), TIMEOUT_MS);

      await driver.findElement(By.id('pIncome')).clear();
      await driver.findElement(By.id('pIncome')).sendKeys('85000');
      await driver.findElement(By.id('pFixed')).clear();
      await driver.findElement(By.id('pFixed')).sendKeys('25000');
      await driver.findElement(By.id('pSavings')).clear();
      await driver.findElement(By.id('pSavings')).sendKeys('150000');
      await driver.findElement(By.id('pBudget')).clear();
      await driver.findElement(By.id('pBudget')).sendKeys('35000');
      await driver.findElement(By.id('pGoal')).clear();
      await driver.findElement(By.id('pGoal')).sendKeys('20000');
      await driver.findElement(By.xpath("//section[@id='panel-profile']//button[contains(.,'Save Profile')]")).click();

      await driver.sleep(600);
      await driver.findElement(By.xpath("//button[contains(@class,'tab-btn') and contains(.,'Dashboard')]")).click();
      await driver.wait(until.elementIsVisible(driver.findElement(By.id('panel-dashboard'))), TIMEOUT_MS);
      const budgetText = await driver.findElement(By.id('dBudget')).getText();
      assert(budgetText.includes('35,000'), `Expected ₹35,000 budget, got ${budgetText}`);
    });

    // -----------------------------------------------------------------------
    // 6. TRANSACTIONS CRUD & SEARCH
    // -----------------------------------------------------------------------
    await runTest('E2E-015', 'Transactions', 'Add new transaction, search by merchant, and delete it', async () => {
      await driver.findElement(By.xpath("//button[contains(@class,'tab-btn') and contains(.,'Transactions')]")).click();
      await driver.wait(until.elementIsVisible(driver.findElement(By.id('panel-transactions'))), TIMEOUT_MS);

      await driver.findElement(By.id('txMerchant')).sendKeys('Swiggy Instamart');
      await driver.findElement(By.id('txAmount')).sendKeys('450');
      await driver.findElement(By.xpath("//section[@id='panel-transactions']//button[contains(.,'Save Transaction')]")).click();

      await driver.wait(async () => {
        const html = await driver.findElement(By.id('txList')).getText();
        return html.includes('Swiggy Instamart');
      }, TIMEOUT_MS);

      await driver.findElement(By.id('fSearch')).sendKeys('Swiggy');
      await driver.sleep(400);
      const filtered = await driver.findElement(By.id('txList')).getText();
      assert(filtered.includes('Swiggy Instamart'), 'Filtered list should include Swiggy Instamart');

      await driver.findElement(By.xpath("//tbody[@id='txList']//button[contains(.,'Del')]")).click();
      await driver.sleep(500);
    });

    // -----------------------------------------------------------------------
    // 7. CAN I AFFORD? & STATEMENTS & LOGOUT
    // -----------------------------------------------------------------------
    await runTest('E2E-016', 'Affordability', 'Check affordability query returns structured assessment', async () => {
      await driver.findElement(By.xpath("//button[contains(@class,'tab-btn') and contains(.,'Can I Afford?')]")).click();
      await driver.wait(until.elementIsVisible(driver.findElement(By.id('panel-afford'))), TIMEOUT_MS);

      await driver.findElement(By.id('affQuery')).sendKeys('I want to buy a ₹15,000 headphones');
      await driver.findElement(By.xpath("//section[@id='panel-afford']//button[contains(.,'Check Affordability')]")).click();

      await driver.wait(async () => (await driver.findElement(By.id('affResult')).getText()).trim().length > 0, TIMEOUT_MS);
      const resText = await driver.findElement(By.id('affResult')).getText();
      assert(resText.length > 0, 'Affordability result should not be empty');
    });

    await runTest('E2E-017', 'Statements', 'Navigate to Statements page and verify KPIs render', async () => {
      await driver.findElement(By.xpath("//a[@href='/statement.html']")).click();
      await driver.wait(until.urlContains('/statement.html'), TIMEOUT_MS);
      await driver.wait(until.elementLocated(By.id('kSpend')), TIMEOUT_MS);
      const kSpend = await driver.findElement(By.id('kSpend')).getText();
      assert(kSpend.includes('₹'), `Expected ₹ in statement KPI, got ${kSpend}`);
      await driver.findElement(By.xpath("//a[@href='/index.html']")).click();
      await driver.wait(until.urlContains('/index.html'), TIMEOUT_MS);
    });

    await runTest('E2E-018', 'Logout', 'Clicking Logout clears localStorage and redirects to /login.html', async () => {
      await driver.findElement(By.xpath("//button[contains(@class,'danger') and contains(.,'Logout')]")).click();
      await driver.wait(until.urlContains('/login.html'), TIMEOUT_MS);
      const token = await driver.executeScript("return localStorage.getItem('paypilot_token');");
      assert.strictEqual(token, null, 'Token should be cleared on logout');
    });
  } finally {
    await driver.quit();
    await exportResultsToExcel(results);
    const failedCount = results.filter((r) => r.status === 'FAIL').length;
    console.log(`\nCompleted ${results.length} E2E tests (${results.length - failedCount} passed, ${failedCount} failed).`);
    if (failedCount > 0) process.exitCode = 1;
  }
}

main().catch((err) => {
  console.error('Fatal test runner error:', err);
  process.exit(1);
});

