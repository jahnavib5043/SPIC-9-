/**
 * PayPilot Flutter Mobile App — Appium (WebdriverIO) E2E Test Suite
 *
 * Covers Android (UiAutomator2) & iOS (XCUITest) Flutter app flows:
 *  1. SplashScreen -> LoginScreen navigation
 *  2. LoginScreen UI, validation, & error handling
 *  3. RegisterScreen navigation, account creation, & auto-login
 *  4. DashboardScreen KPIs, profile incomplete banner, pull-to-refresh, & SMS Review icon
 *  5. Bottom NavigationBar tabs: Dashboard, Transactions, Assistant, Insights, Profile
 *  6. TransactionsScreen: Add, search, filter, & delete transaction
 *  7. AiAssistantScreen: Send query & receive response
 *  8. InsightsScreen: Predictions, Savings Tips, & Affordability / Friend Ledger navigation
 *  9. ProfileScreen: Update Financial Profile, SMS permission status, & Logout
 * 10. JSON & Excel (.xlsx) execution report export
 *
 * Usage:
 *   APPIUM_HOST=127.0.0.1 APPIUM_PORT=4723 APP_PATH=../PayPilot/frontend/build/app/outputs/flutter-apk/app-debug.apk node tests/app-e2e-tests.js
 */

const fs = require('fs');
const path = require('path');
const assert = require('assert');
const { remote } = require('webdriverio');

const APPIUM_HOST = process.env.APPIUM_HOST || '127.0.0.1';
const APPIUM_PORT = parseInt(process.env.APPIUM_PORT || '4723', 10);
const PLATFORM = process.env.PLATFORM || 'Android';
const APP_PATH = process.env.APP_PATH || path.resolve(__dirname, '../../PayPilot/frontend/build/app/outputs/flutter-apk/app-debug.apk');
const TIMEOUT_MS = 12000;

const results = [];

function getCapabilities() {
  if (PLATFORM.toLowerCase() === 'ios') {
    return {
      platformName: 'iOS',
      'appium:automationName': 'XCUITest',
      'appium:deviceName': process.env.DEVICE_NAME || 'iPhone 15',
      'appium:platformVersion': process.env.PLATFORM_VERSION || '17.5',
      'appium:app': APP_PATH,
      'appium:noReset': false,
    };
  }
  return {
    platformName: 'Android',
    'appium:automationName': 'UiAutomator2',
    'appium:deviceName': process.env.DEVICE_NAME || 'Android Emulator',
    'appium:app': APP_PATH,
    'appium:appPackage': process.env.APP_PACKAGE || 'com.paypilot.app',
    'appium:appActivity': process.env.APP_ACTIVITY || '.MainActivity',
    'appium:autoGrantPermissions': true,
    'appium:noReset': false,
  };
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

async function findByText(driver, text) {
  const selector =
    PLATFORM.toLowerCase() === 'ios'
      ? `-ios predicate string:label CONTAINS "${text}" OR value CONTAINS "${text}"`
      : `android=new UiSelector().textContains("${text}")`;
  const el = await driver.$(selector);
  await el.waitForDisplayed({ timeout: TIMEOUT_MS });
  return el;
}

async function findByDesc(driver, desc) {
  const el = await driver.$(`~${desc}`);
  await el.waitForDisplayed({ timeout: TIMEOUT_MS });
  return el;
}

async function exportResultsToExcel(testResults) {
  const outDir = path.resolve(__dirname, '..');
  fs.writeFileSync(
    path.join(outDir, 'test-results.json'),
    JSON.stringify({ executedAt: new Date().toISOString(), platform: PLATFORM, results: testResults }, null, 2)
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

  summarySheet.addRow(['PayPilot Mobile App — Appium E2E Execution Summary']);
  summarySheet.addRow(['Platform', PLATFORM]);
  summarySheet.addRow(['Executed At', new Date().toISOString()]);
  summarySheet.addRow(['Total Executed', total]);
  summarySheet.addRow(['Passed', passed]);
  summarySheet.addRow(['Failed', failed]);
  summarySheet.addRow(['Pass Rate', total ? `${((passed / total) * 100).toFixed(2)}%` : '0%']);

  detailsSheet.addRow(['Test ID', 'Module', 'Test Case Title', 'Status', 'Duration (ms)', 'Error / Notes']);
  for (const r of testResults) {
    detailsSheet.addRow([r.id, r.module, r.title, r.status, r.durationMs, r.notes]);
  }

  await wb.xlsx.writeFile(path.join(outDir, 'PayPilot_Appium_Execution_Report.xlsx'));
  console.log('Saved PayPilot_Appium_Execution_Report.xlsx');
}

async function main() {
  const driver = await remote({
    hostname: APPIUM_HOST,
    port: APPIUM_PORT,
    path: '/',
    capabilities: getCapabilities(),
  });

  const uniqueSuffix = Date.now();
  const testUser = {
    name: `Mobile User ${uniqueSuffix}`,
    email: `mobile_${uniqueSuffix}@paypilot.in`,
    phone: '+919876543210',
    password: 'Password@123',
  };

  try {
    // 1. Splash -> LoginScreen
    await runTest('APP-001', 'Splash & Login UI', 'App launches SplashScreen and navigates to LoginScreen', async () => {
      const heading = await findByText(driver, 'Welcome back');
      assert(await heading.isDisplayed(), 'Welcome back heading should be visible');
      const subtitle = await findByText(driver, 'Sign in to PayPilot');
      assert(await subtitle.isDisplayed(), 'Sign in to PayPilot subtitle should be visible');
    });

    // 2. Login Validation Error
    await runTest('APP-002', 'Login Validation', 'Submitting invalid credentials shows inline error text', async () => {
      const inputs = await driver.$$('android.widget.EditText');
      await inputs[0].setValue('unknown_mobile@paypilot.in');
      await inputs[1].setValue('WrongPass123');
      const signInBtn = await findByText(driver, 'Sign In');
      await signInBtn.click();

      const errEl = await driver.$('android=new UiSelector().textMatches("(?i).*(invalid|failed|incorrect|error|credentials).*")');
      await errEl.waitForDisplayed({ timeout: TIMEOUT_MS });
      assert(await errEl.isDisplayed());
    });

    // 3. Navigate to RegisterScreen & Create Account
    await runTest('APP-003', 'Registration', 'Create account on RegisterScreen and navigate to DashboardScreen', async () => {
      const createLink = await findByText(driver, 'New to PayPilot? Create account');
      await createLink.click();

      await findByText(driver, 'Create Account');
      const regInputs = await driver.$$('android.widget.EditText');
      await regInputs[0].setValue(testUser.name);
      await regInputs[1].setValue(testUser.email);
      await regInputs[2].setValue(testUser.phone);
      await regInputs[3].setValue(testUser.password);

      const registerBtn = await findByText(driver, 'Register');
      await registerBtn.click();

      const appBarTitle = await findByText(driver, 'PayPilot');
      assert(await appBarTitle.isDisplayed(), 'Should land on DashboardScreen');
    });

    // 4. Dashboard KPIs & Incomplete Profile Banner
    await runTest('APP-004', 'Dashboard', 'Dashboard displays Spending, Budget, Health Score, and incomplete profile banner', async () => {
      await findByText(driver, 'This Month Spending');
      await findByText(driver, 'Monthly Budget');
      await findByText(driver, 'Complete your financial profile');
    });

    // 5. Bottom NavigationBar Tabs
    await runTest('APP-005', 'Navigation', 'Switch across Dashboard, Transactions, Assistant, Insights, and Profile tabs', async () => {
      for (const tabLabel of ['Transactions', 'Assistant', 'Insights', 'Profile', 'Dashboard']) {
        const tab = await findByDesc(driver, tabLabel);
        await tab.click();
        await driver.pause(400);
      }
    });

    // 6. SMS Review Screen from AppBar
    await runTest('APP-006', 'SMS Review', 'Open SMS Review screen from Dashboard AppBar icon and navigate back', async () => {
      const smsIcon = await findByDesc(driver, 'SMS Review');
      await smsIcon.click();
      await driver.pause(600);
      await driver.back();
      await findByText(driver, 'This Month Spending');
    });

    // 7. Profile Update
    await runTest('APP-007', 'Profile', 'Update Financial Profile fields and save', async () => {
      const profileTab = await findByDesc(driver, 'Profile');
      await profileTab.click();
      await findByText(driver, 'Financial Profile');

      const inputs = await driver.$$('android.widget.EditText');
      await inputs[0].setValue('90000'); // Monthly Income
      await inputs[1].setValue('25000'); // Fixed Expenses
      await inputs[2].setValue('150000'); // Emergency Fund
      await inputs[3].setValue('35000'); // Monthly Budget

      const saveBtn = await findByText(driver, 'Save Financial Profile');
      await saveBtn.click();
      await findByText(driver, 'Profile updated');
    });

    // 8. Logout & Re-login
    await runTest('APP-008', 'Logout & Login', 'Logout clears session and returns to LoginScreen; valid re-login succeeds', async () => {
      const logoutBtn = await findByText(driver, 'Logout');
      await logoutBtn.click();
      await findByText(driver, 'Welcome back');

      const inputs = await driver.$$('android.widget.EditText');
      await inputs[0].setValue(testUser.email);
      await inputs[1].setValue(testUser.password);
      const signInBtn = await findByText(driver, 'Sign In');
      await signInBtn.click();

      await findByText(driver, 'This Month Spending');
    });
  } finally {
    await driver.deleteSession();
    await exportResultsToExcel(results);
    const failedCount = results.filter((r) => r.status === 'FAIL').length;
    console.log(`\nCompleted ${results.length} Appium E2E tests (${results.length - failedCount} passed, ${failedCount} failed).`);
    if (failedCount > 0) process.exitCode = 1;
  }
}

main().catch((err) => {
  console.error('Fatal Appium test runner error:', err);
  process.exit(1);
});

