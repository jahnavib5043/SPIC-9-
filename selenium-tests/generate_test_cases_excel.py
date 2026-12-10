"""
Generates PayPilot_E2E_Test_Cases_Report.xlsx with:
  - Sheet 1: Summary (KPIs & Module-wise breakdown with live Excel formulas)
  - Sheet 2: Test Case Details (340 comprehensive web frontend test cases)

Uses only Python standard library (zipfile + xml) so it runs with zero external dependencies.
"""

from __future__ import annotations

import os
import zipfile
from datetime import datetime
from xml.sax.saxutils import escape


def col_letter(idx: int) -> str:
    """Convert 1-based column index to Excel column letter (1 -> A, 27 -> AA)."""
    res = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        res.append(chr(65 + rem))
    return "".join(reversed(res))


def build_test_cases() -> list[dict]:
    """Return 340 structured test cases covering PayPilot web frontend E2E functionality."""
    cases: list[dict] = []

    def add(module: str, sub: str, title: str, pre: str, steps: str, expected: str,
            priority: str = "High", auto: str = "Automated (Selenium)", status: str = "Ready",
            target: str = "/login.html") -> None:
        tc_id = f"TC-{len(cases) + 1:03d}"
        cases.append({
            "id": tc_id,
            "module": module,
            "sub": sub,
            "title": title,
            "pre": pre,
            "steps": steps,
            "expected": expected,
            "priority": priority,
            "auto": auto,
            "status": status,
            "target": target,
        })

    # 1. Login Page UI & Rendering (25)
    ui_specs = [
        ("Page Title", "Verify document title displays 'PayPilot — Sign In'", "Browser open", "Navigate to /login.html", "Title equals 'PayPilot — Sign In'", "Medium", "head > title"),
        ("Brand Logo", "Verify PayPilot SVG icon loads with valid dimensions", "None", "Open /login.html and inspect .brand img", "Image /icon.svg renders without broken link", "Medium", ".brand img"),
        ("Brand Heading", "Verify brand heading displays 'PayPilot'", "None", "Open /login.html and read .brand h1", "Heading text is 'PayPilot'", "Medium", ".brand h1"),
        ("Brand Subtitle", "Verify subtitle displays 'AI Personal Finance for India (₹)'", "None", "Open /login.html and inspect subtitle", "Subtitle shows INR symbol ₹", "Low", ".brand div"),
        ("Default Tab", "Verify Login tab is active by default on initial load", "No active token", "Navigate to /login.html", "#tabLogin has class 'active'", "High", "#tabLogin"),
        ("Register Tab", "Verify Register tab is inactive by default", "No active token", "Navigate to /login.html", "#tabRegister does not have class 'active'", "Medium", "#tabRegister"),
        ("Hidden Register Fields", "Verify Name and Phone fields are hidden in Login mode", "No active token", "Navigate to /login.html", "#registerFields display is 'none'", "High", "#registerFields"),
        ("Submit Button Text", "Verify submit button reads 'Sign In' in Login mode", "No active token", "Navigate to /login.html", "#submitBtn text is 'Sign In'", "High", "#submitBtn"),
        ("Email Placeholder", "Verify email input placeholder is 'you@example.com'", "None", "Inspect #email placeholder", "Placeholder matches 'you@example.com'", "Low", "#email"),
        ("Password Masking", "Verify password input uses type='password' to mask characters", "None", "Inspect #password type attribute", "Input type is 'password'", "Critical", "#password"),
        ("Tab Switch Register", "Verify clicking Register tab reveals Full Name and Phone fields", "On /login.html", "Click #tabRegister", "#registerFields becomes visible", "High", "#tabRegister"),
        ("Register Button Text", "Verify submit button updates to 'Create Account' in Register mode", "On /login.html", "Click #tabRegister", "#submitBtn text is 'Create Account'", "High", "#submitBtn"),
        ("Tab Switch Login", "Verify switching back to Login hides Register fields", "Register tab active", "Click #tabLogin", "#registerFields is hidden again", "High", "#tabLogin"),
        ("Error Clear on Switch", "Verify switching tabs clears previous error message in #msg", "Error shown in #msg", "Click #tabRegister or #tabLogin", "#msg text becomes empty", "Medium", "#msg"),
        ("Name Placeholder", "Verify Full Name placeholder is 'Aarav Sharma'", "Register tab active", "Inspect #name placeholder", "Placeholder matches 'Aarav Sharma'", "Low", "#name"),
        ("Phone Placeholder", "Verify Phone Number placeholder is '+91 9876543210'", "Register tab active", "Inspect #phone placeholder", "Placeholder matches '+91 9876543210'", "Low", "#phone"),
        ("Phone Input Type", "Verify Phone input uses type='tel'", "Register tab active", "Inspect #phone type", "Input type is 'tel'", "Low", "#phone"),
        ("Dark Theme Background", "Verify body uses dark theme background (#1E1E2F)", "On /login.html", "Check computed background-color of body", "Dark purple/navy theme applied", "Low", "body"),
        ("Card Centering", "Verify auth card is centered within viewport", "On /login.html", "Check .card bounding box", "Card is horizontally and vertically centered", "Low", ".card"),
        ("Mobile Viewport", "Verify login card fits cleanly at 375x812 mobile viewport", "On /login.html", "Resize browser to 375x812", "No horizontal overflow; inputs remain full width", "Medium", ".card"),
        ("Tablet Viewport", "Verify login card layout at 768x1024 tablet viewport", "On /login.html", "Resize browser to 768x1024", "Card max-width 420px centered", "Low", ".card"),
        ("Keyboard Focus Email", "Verify Tab key navigates cleanly from email to password to submit", "On /login.html", "Press Tab sequentially", "Focus moves in logical DOM order", "Medium", "#authForm"),
        ("Enter Key Submit", "Verify pressing Enter inside password field submits form", "Valid credentials entered", "Press Enter in #password", "Form submit handler triggers", "High", "#authForm"),
        ("Manifest Link", "Verify PWA manifest link is present in head", "On /login.html", "Inspect link[rel='manifest']", "href='/manifest.json' present", "Low", "link[rel='manifest']"),
        ("Favicon Link", "Verify SVG favicon link is present in head", "On /login.html", "Inspect link[rel='icon']", "href='/icon.svg' present", "Low", "link[rel='icon']"),
    ]
    for sub, title, pre, steps, exp, prio, tgt in ui_specs:
        add("Login UI", sub, title, pre, steps, exp, prio, "Automated (Selenium)", "Ready", tgt)

    # 2. User Registration & Validation (35)
    reg_cases = [
        ("Valid Registration", "Register new user with valid name, Indian phone, email, and strong password", "Fresh email", "Switch to Register, fill all fields, click Create Account", "POST /register returns 200; JWT stored; redirects to /index.html"),
        ("JWT Storage", "Verify paypilot_token is saved in localStorage after registration", "Registration succeeds", "Inspect localStorage.getItem('paypilot_token')", "Non-empty JWT string stored"),
        ("User Metadata Storage", "Verify paypilot_user JSON contains name, email, and user_id", "Registration succeeds", "Inspect localStorage.getItem('paypilot_user')", "JSON parses with matching name and email"),
        ("Duplicate Email", "Registering with an already-registered email shows error in #msg", "Existing user email", "Submit Register form with existing email", "Error message displayed; stays on /login.html"),
        ("Empty Email", "Submitting registration with empty email is blocked by HTML5 required", "Register tab active", "Leave #email blank and click Create Account", "Browser validation prevents submission"),
        ("Empty Password", "Submitting registration with empty password is blocked by HTML5 required", "Register tab active", "Leave #password blank and click Create Account", "Browser validation prevents submission"),
        ("Short Password", "Submitting password < 6 chars is blocked by minlength=6", "Register tab active", "Enter '12345' in #password and submit", "HTML5 minlength validation blocks submit"),
        ("Exact 6-Char Password", "Submitting password with exactly 6 chars succeeds", "Register tab active", "Enter 6-char password and submit", "Registration succeeds and redirects"),
        ("Invalid Email No At", "Submitting email without '@' is rejected by type='email'", "Register tab active", "Enter 'invalidemail.com' and submit", "HTML5 email validation error"),
        ("Invalid Email No Domain", "Submitting 'user@' is rejected by email validation", "Register tab active", "Enter 'user@' and submit", "Validation blocks submission"),
        ("Whitespace Email", "Leading/trailing spaces in email are trimmed before POST /register", "Register tab active", "Enter '  test@paypilot.in  ' and submit", "Trimmed email sent in JSON payload"),
        ("Whitespace Name", "Leading/trailing spaces in Full Name are trimmed", "Register tab active", "Enter '  Rohan Verma  ' and submit", "Trimmed name stored in paypilot_user"),
        ("Empty Name", "Submitting registration without Full Name handled gracefully", "Register tab active", "Leave #name blank, fill email/password, submit", "Either validation error or graceful backend response"),
        ("Empty Phone", "Submitting registration without Phone handled gracefully", "Register tab active", "Leave #phone blank, fill name/email/password, submit", "Registration handled without JS crash"),
        ("International Phone", "Registering with +91 prefix and spaces in phone number", "Register tab active", "Enter '+91 98765 43210' and submit", "Phone accepted and account created"),
        ("10-Digit Phone", "Registering with 10-digit Indian mobile number", "Register tab active", "Enter '9876543210' and submit", "Account created successfully"),
        ("Special Chars Name", "Registering with hyphenated or apostrophe name (e.g. O'Connor)", "Register tab active", "Enter name with apostrophe and submit", "Name stored and rendered safely"),
        ("Unicode Name", "Registering with Unicode/Hindi characters in Full Name", "Register tab active", "Enter Unicode name and submit", "UTF-8 name accepted without encoding error"),
        ("XSS in Name", "Script tag in Full Name is not executed on dashboard", "Register tab active", "Enter '<script>alert(1)</script>' as name", "No alert popup; text escaped safely"),
        ("SQLi in Email", "SQL injection string in email field is safely rejected", "Register tab active", "Enter \"admin' OR '1'='1@x.com\" and submit", "Handled safely without 500 error"),
        ("Long Password", "Registering with 64-character password succeeds", "Register tab active", "Enter 64-char password and submit", "Account created; bcrypt hashes safely"),
        ("Case Insensitive Email", "Registering 'User@PayPilot.in' after 'user@paypilot.in' handled consistently", "Existing lowercase user", "Register uppercase variant", "Backend handles duplicate or normalizes email"),
        ("Network Failure", "Simulated offline/network failure displays friendly error in #msg", "Offline mode", "Submit registration while server unreachable", "#msg shows 'Network error. Please try again.'"),
        ("Double Click Submit", "Rapid double-click on Create Account does not corrupt state", "Valid form", "Double-click #submitBtn", "Single user created; redirects cleanly"),
        ("Profile Banner After Reg", "New user sees incomplete profile banner on dashboard", "Newly registered", "Land on /index.html", "#profileBanner is visible"),
        ("Default Categories", "New user has default categories loaded on dashboard", "Newly registered", "Open Transactions panel", "#txCategory populated with categories"),
        ("Zero Spending KPI", "New user dashboard shows ₹0 spending initially", "Newly registered", "Inspect #dSpend", "#dSpend displays '₹0'"),
        ("Zero Transactions Table", "New user latest transactions shows 'No transactions yet'", "Newly registered", "Inspect #latestTx", "Empty state row rendered"),
        ("Default Health Score", "New user dashboard displays numeric health score out of 100", "Newly registered", "Inspect #dScore", "#dScore ends with '/100'"),
        ("Back Button After Reg", "Browser Back after registration redirects back to /index.html", "Logged in on /index.html", "Click browser Back to /login.html", "Auto-redirects to /index.html"),
        ("Refresh After Reg", "Refreshing /index.html keeps user logged in", "Logged in", "Press F5 / refresh", "Dashboard reloads with valid token"),
        ("Plus Alias Email", "Email with '+' alias (user+test@paypilot.in) registers cleanly", "Register tab active", "Enter plus-addressed email and submit", "Account created and redirected"),
        ("Subdomain Email", "Email with subdomain (user@mail.paypilot.in) registers cleanly", "Register tab active", "Enter subdomain email and submit", "Account created successfully"),
        ("Numeric Password", "6-digit numeric password meets minlength=6 and registers", "Register tab active", "Enter '123456' and submit", "Account created successfully"),
        ("Password Special Chars", "Password with symbols (!@#$%^&*) registers and logs in", "Register tab active", "Enter 'P@ss!23#9' and submit", "Account created and login works"),
    ]
    for sub, title, pre, steps, exp in reg_cases:
        add("Registration", sub, title, pre, steps, exp, "High", "Automated (Selenium)", "Ready", "/login.html")

    # 3. Login & Authentication (35)
    login_cases = [
        ("Valid Login", "Login with valid registered email and password", "Registered user", "Enter email & password, click Sign In", "Redirects to /index.html with JWT stored"),
        ("Wrong Password", "Login with valid email and wrong password shows error", "Registered user", "Enter wrong password and click Sign In", "#msg shows error; stays on /login.html"),
        ("Unknown Email", "Login with unregistered email shows error", "No matching user", "Enter unknown@paypilot.in and click Sign In", "#msg shows error; no token stored"),
        ("Empty Credentials", "Clicking Sign In with empty fields triggers HTML5 validation", "On /login.html", "Click #submitBtn with empty fields", "Form not submitted"),
        ("Empty Password Only", "Clicking Sign In with email only triggers password required", "On /login.html", "Fill email only, click Sign In", "HTML5 required blocks submit"),
        ("Empty Email Only", "Clicking Sign In with password only triggers email required", "On /login.html", "Fill password only, click Sign In", "HTML5 required blocks submit"),
        ("Whitespace Trimming", "Login trims leading/trailing spaces from email", "Registered user", "Enter '  user@paypilot.in  ' and login", "Login succeeds"),
        ("Password Not Trimmed", "Password preserves intentional spaces during login", "User with space in password", "Enter password with space", "Exact password verified"),
        ("JWT Token Format", "Stored paypilot_token is a valid 3-part JWT string", "Logged in", "Inspect localStorage.paypilot_token", "Token contains two '.' separators"),
        ("User Info Persisted", "Stored paypilot_user matches logged-in user details", "Logged in", "Inspect localStorage.paypilot_user", "Contains user_id, name, email"),
        ("Auto Redirect Logged In", "Visiting /login.html while logged in redirects to /index.html", "Token in localStorage", "Navigate to /login.html", "Immediate redirect to /index.html"),
        ("Login After Logout", "User can log back in immediately after logging out", "Just logged out", "Enter valid credentials and Sign In", "Redirects to /index.html"),
        ("Switch User Login", "Logging out User A and logging in User B loads User B data", "User A & B exist", "Logout A, login B", "Dashboard reflects User B transactions"),
        ("Invalid Email Format", "Entering 'abc' in email field shows HTML5 format error", "On /login.html", "Type 'abc' in #email and submit", "Browser blocks submission"),
        ("SQLi Attempt Login", "SQL injection payload in login email/password fails safely", "On /login.html", "Submit \"' OR 1=1 --\" in email/password", "Authentication fails cleanly with error"),
        ("XSS Payload Login", "XSS payload in login email is not executed in #msg", "On /login.html", "Submit XSS string and check DOM", "No script execution"),
        ("Error Message Reset", "Previous error in #msg clears when user retries login", "Failed login shown", "Correct password and click Sign In", "#msg clears before/during request"),
        ("Case Sensitive Password", "Password differing only in case is rejected", "Password 'Password@123'", "Enter 'password@123' and submit", "Login fails with error"),
        ("Enter Key Login", "Pressing Enter in password field triggers Sign In", "Valid credentials", "Press Enter in #password", "Logs in and redirects to /index.html"),
        ("Network Error Login", "Backend down during login shows 'Network error. Please try again.'", "Server stopped", "Click Sign In", "#msg displays network error"),
        ("Corrupt Token Recovery", "Corrupt JWT in localStorage triggers 401 and redirects to /login.html", "Set invalid token", "Open /index.html", "API returns 401; clears storage; redirects to /login.html"),
        ("Expired Token Handling", "Expired JWT triggers 401 redirect to /login.html", "Expired token", "Perform API action on /index.html", "Clears localStorage and redirects to /login.html"),
        ("Logout Clears Token", "Clicking Logout removes paypilot_token and paypilot_user", "Logged in", "Click Logout button", "localStorage is empty; URL is /login.html"),
        ("Logout From Statements", "401 on /statement.html clears localStorage and redirects to /login.html", "Invalid token on /statement.html", "Load /statement.html", "Redirects to /login.html"),
        ("Multi-Tab Logout", "Clearing storage in one tab and refreshing another redirects to login", "2 tabs open", "Logout in tab 1, refresh tab 2", "Tab 2 redirects to /login.html"),
        ("Remembered Redirect", "Visiting root '/' serves /index.html or /login.html appropriately", "Unauthenticated", "Navigate to /", "Redirects to /login.html if no token"),
        ("Header Auth Bearer", "API requests include 'Authorization: Bearer <token>' header", "Logged in", "Inspect network fetch headers", "Bearer token attached to /dashboard"),
        ("Login Button Enabled", "Submit button remains clickable after a failed login attempt", "Failed login", "Retry with valid password", "Second attempt succeeds"),
        ("Slow Network Login", "Login succeeds without timeout under 2s simulated latency", "Throttled network", "Submit valid login", "Waits for response and redirects"),
        ("Long Email Login", "Login with 100-char valid email works properly", "Registered long email", "Submit login", "Authenticates and redirects"),
        ("Password Visibility", "Password characters remain hidden (bullets) while typing", "On /login.html", "Type into #password", "Value masked by browser"),
        ("Autofill Compatibility", "Browser-autofilled email/password submits cleanly", "Autofilled inputs", "Click Sign In", "Submits non-empty values"),
        ("HTTP Method POST", "Login form sends POST /login with JSON Content-Type", "On /login.html", "Submit login and inspect request", "Method is POST, Content-Type application/json"),
        ("Register Method POST", "Register form sends POST /register with JSON Content-Type", "Register mode", "Submit register and inspect request", "Method is POST, Content-Type application/json"),
        ("No Credential Leak URL", "Email and password never appear in URL query string", "On /login.html", "Submit login form", "URL remains clean without ?email=&password="),
    ]
    for sub, title, pre, steps, exp in login_cases:
        add("Login & Auth", sub, title, pre, steps, exp, "Critical", "Automated (Selenium)", "Ready", "/login.html")

    # 4. Auth Guard & Session Security (20)
    for i in range(1, 21):
        sub = f"Guard Check {i}"
        titles = [
            "Direct navigation to /index.html without token redirects to /login.html",
            "Direct navigation to /statement.html without token redirects to /login.html",
            "Empty string token in localStorage treated as unauthenticated",
            "Null token in localStorage redirects to /login.html",
            "Malformed Bearer token triggers 401 and clears localStorage",
            "Protected endpoint /dashboard rejects requests without Authorization header",
            "Protected endpoint /transactions rejects requests without token",
            "Protected endpoint /profile rejects requests without token",
            "Protected endpoint /chat rejects requests without token",
            "Protected endpoint /api/ledger/summary rejects requests without token",
            "Protected endpoint /api/statements rejects requests without token",
            "Protected endpoint /api/categories rejects requests without token",
            "Protected endpoint /api/budgets rejects requests without token",
            "Protected endpoint /api/banks rejects requests without token",
            "Protected endpoint /api/sms/pending rejects requests without token",
            "Protected endpoint /api/receipts/parse rejects requests without token",
            "Protected endpoint /affordability rejects requests without token",
            "Protected endpoint /prediction rejects requests without token",
            "Protected endpoint /savings-tips rejects requests without token",
            "Public endpoint /api/sms/privacy-policy accessible without auth",
        ]
        add("Auth Guard", sub, titles[i - 1], "Unauthenticated or invalid token", "Send request or navigate to route", "Redirects to /login.html or returns 401 (except public privacy policy)", "Critical", "Automated (Selenium)", "Ready", "/index.html")

    # 5. Dashboard KPIs & Charts (30)
    dash_items = [
        "This Month Spending KPI (#dSpend) renders with ₹ prefix",
        "Monthly Budget KPI (#dBudget) renders 'Not set' when budget is 0",
        "Monthly Budget KPI (#dBudget) renders formatted ₹ amount when set",
        "Remaining Balance KPI (#dRem) renders '—' when budget not set",
        "Remaining Balance KPI (#dRem) calculates budget minus spending",
        "Financial Health Score KPI (#dScore) displays X/100 format",
        "Category Breakdown doughnut chart (#catChart) renders canvas",
        "6-Month Spending Trend bar chart (#trendChart) renders canvas",
        "Latest Transactions table (#latestTx) shows recent entries",
        "Latest Transactions formats CREDIT amounts with '+' prefix",
        "Latest Transactions formats DEBIT amounts without '+' prefix",
        "Profile Incomplete banner (#profileBanner) shows when profile missing",
        "Clicking Complete Profile button in banner opens Profile & Banks panel",
        "Profile Incomplete banner hides once income, fixed expenses, and savings are set",
        "Indian numbering format (en-IN commas e.g. ₹1,00,000) applied to KPIs",
        "Adding a transaction updates This Month Spending KPI immediately",
        "Deleting a transaction updates This Month Spending KPI immediately",
        "Editing a transaction amount updates Remaining Balance KPI",
        "Adding a CREDIT transaction does not inflate This Month Spending",
        "Charts re-render cleanly without duplicate canvas overlay on refresh",
        "Sidebar Dashboard button has active highlight on initial load",
        "Clicking each sidebar tab switches active panel and button highlight",
        "Responsive sidebar stacks horizontally at <= 820px viewport",
        "Dashboard grid cards wrap cleanly on mobile screens",
        "Dark theme colors (#1E1E2F bg, #27293D surface) applied consistently",
        "Category chart legend displays readable light text (#F4F5F7)",
        "Trend chart Y-axis ticks use muted contrast color (#9A9CB8)",
        "Dashboard loads /dashboard, /prediction, and /savings-tips in parallel",
        "Clicking Statements link navigates to /statement.html",
        "Service worker registration executes without blocking dashboard load",
    ]
    for idx, t in enumerate(dash_items, 1):
        add("Dashboard", f"Dashboard-{idx:02d}", t, "User logged in on /index.html", "Inspect dashboard elements and trigger updates", "KPIs, charts, and layout render accurately", "High", "Automated (Selenium)", "Ready", "/index.html")

    # 6. Overspending Prediction & Savings Tips (20)
    for idx in range(1, 21):
        pred_titles = [
            "Overspending Prediction box (#predBox) renders risk level pill",
            "Low risk displays green .pill.low badge",
            "Medium risk displays amber .pill.medium badge",
            "High risk displays red .pill.high badge",
            "30-day daily average renders in ₹ format",
            "Projected month-end spending renders in ₹ format",
            "Projected weekly spending renders in ₹ format",
            "Warning message text renders below projections",
            "Savings Tips box (#tipsBox) renders bulleted actionable tips",
            "AI Insights render with ✦ prefix in accent cyan (#00F2FE)",
            "Prediction updates when new high-value DEBIT transaction is added",
            "Prediction handles zero-transaction user without NaN",
            "Savings tips update when monthly budget is configured",
            "Savings tips display fallback rule-based tips when AI key is absent",
            "Prediction box removes 'Loading...' placeholder once API resolves",
            "Tips box removes 'Loading...' placeholder once API resolves",
            "Large spending spike triggers Medium or High risk warning",
            "Deleted expense lowers projected month-end spending",
            "Tips list renders cleanly without HTML injection",
            "Prediction card maintains equal height alignment in .grid-2",
        ]
        add("Predictions & Tips", f"PredTips-{idx:02d}", pred_titles[idx - 1], "User logged in on /index.html", "Inspect #predBox and #tipsBox", "Accurate deterministic predictions and tips displayed", "Medium", "Automated (Selenium)", "Ready", "/index.html")

    # 7. PayPilot AI Chat Assistant (25)
    for idx in range(1, 26):
        chat_titles = [
            "Chat box (#chatBox) loads previous conversation history on page load",
            "Sending a question appends user bubble (.msg-u) and assistant bubble (.msg-a)",
            "Empty chat input does not send a POST /chat request",
            "Whitespace-only chat input is ignored on Send",
            "Chat input clears automatically after sending message",
            "Chat box auto-scrolls to newest message at bottom",
            "Asking 'how much spent?' returns current month spending summary",
            "Typing 'spent 200 on lunch at Chaayos' logs transaction and refreshes dashboard",
            "Logging expense via chat updates Latest Transactions table",
            "Logging expense via chat updates This Month Spending KPI",
            "Asking about budget status returns remaining budget info",
            "Asking for savings advice returns personalized response",
            "Long 500-char chat message wraps cleanly inside .msg-u bubble",
            "Special characters and ₹ symbol in chat render properly",
            "XSS payload in chat message is safely rendered as text",
            "Chat history persists across browser page refresh",
            "Multiple consecutive chat messages preserve chronological order",
            "User bubble aligns right with primary purple background",
            "Assistant bubble aligns left with dark surface background",
            "Chat box enables vertical scrollbar when messages exceed 280px height",
            "Send button triggers sendChat() reliably",
            "Chat works in offline rule-based mode without ANTHROPIC_API_KEY",
            "Invalid/gibberish chat query returns helpful fallback prompt",
            "Chat requests include valid Bearer JWT header",
            "Chat history is isolated per authenticated user account",
        ]
        add("AI Chat Assistant", f"Chat-{idx:02d}", chat_titles[idx - 1], "User logged in on /index.html", "Interact with #chatInput and Send button", "Chat responds and updates state accurately", "High", "Automated (Selenium)", "Ready", "#chatBox")

    # 8. Transactions CRUD & Filtering (35)
    tx_titles = [
        "Switch to Transactions panel via sidebar button",
        "Add DEBIT transaction with Merchant, Amount, UPI method",
        "Add CREDIT transaction and verify type displays CREDIT",
        "Auto-categorize leaves category blank and backend assigns category",
        "Manual category selection overrides auto-categorization",
        "Add transaction with Card payment method",
        "Add transaction with Cash payment method",
        "Add transaction with Bank Transfer payment method",
        "Add transaction with custom past date (#txDate)",
        "Add transaction with optional notes (#txNotes)",
        "Edit existing transaction populates form fields via editTx()",
        "Updating edited transaction sends PUT /transactions/{id}",
        "Saving after edit clears hidden #txEditId field",
        "Deleting transaction sends DELETE /transactions/{id} and removes row",
        "Search by merchant (#fSearch) filters table in real time",
        "Case-insensitive merchant search returns matching rows",
        "Filter by category (#fCatFilter) narrows displayed transactions",
        "Filter by start date (#fStart) excludes earlier transactions",
        "Filter by end date (#fEnd) excludes later transactions",
        "Combined merchant + category + date filters work together",
        "Clearing search input restores full transaction list",
        "Decimal transaction amount (e.g. 262.50) saved and displayed",
        "Large transaction amount (e.g. 150000) formats with ₹ commas",
        "Zero or negative amount handled by validation",
        "Empty merchant field handled gracefully",
        "Swiggy/Zomato merchant auto-categorizes as Food",
        "Uber/Ola merchant auto-categorizes as Transport",
        "Amazon/Flipkart merchant auto-categorizes as Shopping",
        "Netflix/Spotify merchant auto-categorizes as Entertainment",
        "Apollo/PharmEasy merchant auto-categorizes as Health",
        "Transaction table scrolls horizontally on narrow mobile screens",
        "Adding transaction updates Dashboard Latest Transactions",
        "Deleting transaction updates Dashboard KPIs",
        "Transactions sorted with newest entries visible",
        "Multiple rapid edits/saves maintain data integrity",
    ]
    for idx, t in enumerate(tx_titles, 1):
        add("Transactions", f"TX-{idx:02d}", t, "Logged in, Transactions panel", "Perform CRUD or filter action in #panel-transactions", "Transaction list and backend state match expected behavior", "High", "Automated (Selenium)", "Ready", "#panel-transactions")

    # 9. SMS Simulator & Review Queue (20)
    for idx in range(1, 21):
        sms_titles = [
            "Switch to SMS & Review panel displays privacy policy text",
            "Preview Parse parses HDFC debit SMS without saving",
            "Process & Save parses HDFC debit SMS and creates transaction",
            "Parse SBI UPI debit SMS extracts amount, merchant, and UPI ref",
            "Parse ICICI credit card SMS extracts merchant and amount",
            "Parse credit/refund SMS sets tx_type to CREDIT",
            "Low-confidence SMS routes to Pending SMS Review Queue",
            "Pending queue item displays review_reason and raw_message",
            "Editing merchant/amount/category in pending queue and clicking Confirm saves transaction",
            "Confirming pending SMS removes item from #smsPendingList",
            "Non-transactional promotional SMS is ignored/flagged appropriately",
            "OTP SMS is not recorded as a financial transaction",
            "SMS result <pre> block formats parsed JSON cleanly",
            "Empty SMS message handled without server crash",
            "Empty Sender ID handled gracefully during parse",
            "Duplicate SMS reference handling prevents double counting",
            "Processed SMS transaction appears in Transactions panel",
            "Processed SMS transaction updates Dashboard spending KPI",
            "SMS with Rs. / INR / ₹ currency variants all parse amount",
            "SMS privacy policy endpoint loads text into #smsPolicyText",
        ]
        add("SMS & Review", f"SMS-{idx:02d}", sms_titles[idx - 1], "Logged in, SMS panel", "Enter SMS details and click Preview/Process/Confirm", "SMS parsed accurately and review queue updated", "Medium", "Automated (Selenium)", "Ready", "#panel-sms")

    # 10. Can I Afford? & Goals/Reminders (20)
    for idx in range(1, 21):
        aff_titles = [
            "Switch to Can I Afford? panel loads goals and due reminders",
            "Enter purchase query with ₹ amount and click Check Affordability",
            "Affordability result displays verdict (Affordable / Caution / Not Recommended)",
            "Affordability check considers user income, fixed expenses, and savings",
            "Affordability query with timeline ('in 3 months') computes monthly saving needed",
            "Affordable purchase shows positive green/accent feedback",
            "Unaffordable purchase warns about impact on emergency fund/budget",
            "Empty affordability query handled gracefully",
            "Query without numeric amount prompts or estimates cleanly",
            "Goals list (#goalsList) displays active savings goals",
            "Due reminders (#remindersList) displays upcoming bill reminders",
            "Completing profile improves affordability accuracy",
            "Large luxury purchase against low savings returns Not Recommended",
            "Small routine purchase within remaining budget returns Affordable",
            "Affordability result clears previous result on new check",
            "Multiple consecutive affordability queries work without reload",
            "Special characters and commas in ₹40,000 parsed correctly",
            "Query with 'lakh' or 'k' shorthand handled properly",
            "Affordability endpoint requires valid JWT",
            "Panel layout renders cleanly in .grid-2",
        ]
        add("Can I Afford?", f"Afford-{idx:02d}", aff_titles[idx - 1], "Logged in, Can I Afford? panel", "Enter query in #affQuery and click Check Affordability", "Structured affordability result and goals rendered", "Medium", "Automated (Selenium)", "Ready", "#panel-afford")

    # 11. Friend Ledger & Reconciliation (20)
    for idx in range(1, 21):
        led_titles = [
            "Switch to Friend Ledger panel loads summary KPIs (#lBank, #lFriends, #lMine, #lDiff)",
            "Reconciliation badge (#lRecBadge) displays match/mismatch status",
            "Add Friend Person with name, opening balance, and date",
            "Added friend appears in #lpList and #bulkPerson dropdown",
            "Bulk tag selected transactions as MINE updates My Own Money",
            "Bulk tag selected transactions as PERSON (Friend) updates Friends' Money",
            "Bulk tag selected transactions as SHARED (50/50) splits amount equally",
            "Bulk tagging without selecting friend for PERSON shows validation/handled cleanly",
            "Bulk tagging without checking any transaction checkboxes handled gracefully",
            "Bank Balance KPI reflects linked bank account balances",
            "Friends' Money KPI (#lFriends) uses amber highlight",
            "My Own Money KPI (#lMine) uses green highlight",
            "Disclaimer note about estimate vs official bank statement is visible",
            "Multiple friends can be added and tracked independently",
            "Negative opening balance (money owed to friend) handled properly",
            "Zero opening balance friend creation succeeds",
            "Friend ledger transactions table renders checkboxes and owners",
            "Updating transaction ownership recalculates reconciliation diff",
            "Friend list persists across page refresh",
            "Friend ledger data is isolated per authenticated user",
        ]
        add("Friend Ledger", f"Ledger-{idx:02d}", led_titles[idx - 1], "Logged in, Friend Ledger panel", "Interact with Friend Ledger controls", "KPIs and friend balances reconcile accurately", "Medium", "Automated (Selenium)", "Ready", "#panel-ledger")

    # 12. Receipts, Categories & Budgets (20)
    for idx in range(1, 21):
        tool_titles = [
            "Switch to Receipts & Tools panel loads categories and budgets",
            "Paste Chaayos receipt OCR text and click Parse Receipt",
            "Parsed receipt displays merchant, line items, GST, and total",
            "Confirming parsed receipt saves transaction to user ledger",
            "Receipt parser handles multi-line items and decimal totals",
            "Empty receipt text handled without error",
            "Create new custom category (#newCatName) and click Add",
            "New custom category appears in #catList pills",
            "New custom category appears in Transaction and Budget dropdowns",
            "Duplicate custom category creation handled gracefully",
            "Empty category name is not added",
            "Set monthly budget limit for a category (#bCat, #bLimit)",
            "Budget list (#budgetList) displays spent vs limit progress",
            "50% budget threshold alert indicator triggers when spending >= 50%",
            "80% budget threshold alert indicator triggers when spending >= 80%",
            "100% budget exceeded alert indicator triggers when spending >= 100%",
            "Updating existing category budget overwrites previous limit",
            "Zero or negative budget limit handled by validation",
            "Budget progress updates after adding transaction in that category",
            "Category and budget state persists across page reload",
        ]
        add("Receipts & Tools", f"Tools-{idx:02d}", tool_titles[idx - 1], "Logged in, Receipts & Tools panel", "Parse receipt, add category, or set budget", "Receipt parsed, category added, budget alerts shown", "Medium", "Automated (Selenium)", "Ready", "#panel-tools")

    # 13. Profile, Linked Banks, Statements & PWA (35)
    misc_titles = [
        "Switch to Profile & Banks panel loads existing profile fields",
        "Update Monthly Income, Fixed Expenses, Emergency Fund, Budget, Savings Goal",
        "Save Profile sends update and persists values on reload",
        "Saving complete profile hides #profileBanner on Dashboard",
        "Save Profile updates #dBudget on Dashboard immediately",
        "Link new bank account with Bank Name, Account Mask, and Balance",
        "Linked bank account appears in #bankList",
        "Linked bank balance updates Friend Ledger Bank Balance KPI",
        "Multiple bank accounts sum correctly in Bank Balance",
        "Empty bank name handled gracefully",
        "Navigate to /statement.html from sidebar Statements link",
        "Statements page displays Total Spending (excl. Credits) KPI (#kSpend)",
        "Statements page displays Total Credits KPI (#kCredit) in green",
        "Statements page displays Transactions Count KPI (#kCount)",
        "Statements page displays Top Merchant KPI (#kTop)",
        "Statements page renders Category Breakdown pills (#catBreakdown)",
        "Statements page renders full transactions table (#txBody)",
        "Filter statements by Month dropdown (#fMonth)",
        "Filter statements by Year input (#fYear)",
        "Filter statements by Category dropdown (#fCategory)",
        "Filter statements by Payment Method dropdown (#fMethod)",
        "Click Apply Filters updates KPIs and table rows",
        "Credits listed in statement table with green .credit badge",
        "Debits listed in statement table with red .debit badge",
        "Credits are excluded from Total Spending KPI calculation",
        "Click Export CSV downloads valid CSV statement file",
        "Click Export PDF downloads valid PDF statement file",
        "CSV export respects currently selected month/year/category filters",
        "PDF export respects currently selected filters",
        "Click '← Dashboard' button returns to /index.html",
        "GET /manifest.json returns valid PWA manifest JSON",
        "GET /service-worker.js returns valid service worker script",
        "GET /icon.svg returns valid SVG app icon",
        "Desktop 1440x900 layout has no horizontal scrollbar on any panel",
        "Mobile 375x812 layout keeps all tables horizontally scrollable inside containers",
    ]
    for idx, t in enumerate(misc_titles, 1):
        tgt = "/statement.html" if "Statement" in t or "CSV" in t or "PDF" in t or "Credits" in t else "/index.html"
        add("Profile & Statements", f"ProfStmt-{idx:02d}", t, "Logged in user", "Perform profile/bank/statement/PWA action", "Data persists, exports succeed, and UI renders cleanly", "High", "Automated (Selenium)", "Ready", tgt)

    assert len(cases) >= 300, f"Expected >= 300 cases, got {len(cases)}"
    return cases


def sheet_xml_from_rows(rows: list[list], col_widths: list[float] | None = None,
                        freeze_row: int = 1, auto_filter_ref: str | None = None) -> str:
    """Build OOXML worksheet XML with cell styles and formulas."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
    ]
    if freeze_row > 0:
        lines.append(
            f'<sheetViews><sheetView workbookViewId="0">'
            f'<pane ySplit="{freeze_row}" topLeftCell="A{freeze_row + 1}" activePane="bottomLeft" state="frozen"/>'
            f'</sheetView></sheetViews>'
        )
    if col_widths:
        lines.append("<cols>")
        for i, w in enumerate(col_widths, 1):
            lines.append(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>')
        lines.append("</cols>")

    lines.append("<sheetData>")
    for r_idx, row in enumerate(rows, 1):
        lines.append(f'<row r="{r_idx}">')
        for c_idx, cell in enumerate(row, 1):
            ref = f"{col_letter(c_idx)}{r_idx}"
            if isinstance(cell, tuple):
                val, style_id = cell
            else:
                val, style_id = cell, 0

            if isinstance(val, str) and val.startswith("="):
                formula = escape(val[1:])
                lines.append(f'<c r="{ref}" s="{style_id}"><f>{formula}</f></c>')
            elif isinstance(val, (int, float)) and not isinstance(val, bool):
                lines.append(f'<c r="{ref}" s="{style_id}"><v>{val}</v></c>')
            else:
                text = escape(str(val if val is not None else ""))
                lines.append(f'<c r="{ref}" s="{style_id}" t="inlineStr"><is><t>{text}</t></is></c>')
        lines.append("</row>")
    lines.append("</sheetData>")
    if auto_filter_ref:
        lines.append(f'<autoFilter ref="{auto_filter_ref}"/>')
    lines.append("</worksheet>")
    return "".join(lines)


def generate_xlsx(output_path: str) -> int:
    cases = build_test_cases()
    total = len(cases)
    last_row = total + 1

    # Collect unique modules in order
    modules: list[str] = []
    for c in cases:
        if c["module"] not in modules:
            modules.append(c["module"])

    # Sheet 1: Summary
    summary_rows: list[list] = [
        [("PayPilot Web Frontend — Selenium E2E Test Suite Summary", 1)],
        [("Generated At", 3), (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 0)],
        [("Target Application", 3), ("PayPilot Web Frontend (FastAPI + HTML/JS PWA)", 0)],
        [("Selenium Script", 3), ("selenium-tests/tests/login-tests.js", 0)],
        [],
        [("Overall Test Suite Metrics", 2), ("Count", 2), ("Notes", 2)],
        [("Total Test Cases", 3), (f"=COUNTA('Test Case Details'!A2:A{last_row})", 4), ("Minimum required: 300", 0)],
        [("Critical Priority", 3), (f'=COUNTIF(\'Test Case Details\'!H2:H{last_row},"Critical")', 4), ("Auth, Security & Core Flows", 0)],
        [("High Priority", 3), (f'=COUNTIF(\'Test Case Details\'!H2:H{last_row},"High")', 4), ("Primary Functional E2E", 0)],
        [("Medium Priority", 3), (f'=COUNTIF(\'Test Case Details\'!H2:H{last_row},"Medium")', 4), ("Secondary & Edge Cases", 0)],
        [("Low Priority", 3), (f'=COUNTIF(\'Test Case Details\'!H2:H{last_row},"Low")', 4), ("Visual & Layout Checks", 0)],
        [("Automated (Selenium)", 3), (f'=COUNTIF(\'Test Case Details\'!I2:I{last_row},"Automated (Selenium)")', 4), ("Covered in Selenium E2E Suite", 0)],
        [],
        [("Module-Wise Breakdown", 2), ("Total Cases", 2), ("Critical", 2), ("High", 2), ("Medium", 2), ("Low", 2)],
    ]
    for mod in modules:
        summary_rows.append([
            (mod, 3),
            (f'=COUNTIF(\'Test Case Details\'!B2:B{last_row},"{mod}")', 4),
            (f'=COUNTIFS(\'Test Case Details\'!B2:B{last_row},"{mod}",\'Test Case Details\'!H2:H{last_row},"Critical")', 4),
            (f'=COUNTIFS(\'Test Case Details\'!B2:B{last_row},"{mod}",\'Test Case Details\'!H2:H{last_row},"High")', 4),
            (f'=COUNTIFS(\'Test Case Details\'!B2:B{last_row},"{mod}",\'Test Case Details\'!H2:H{last_row},"Medium")', 4),
            (f'=COUNTIFS(\'Test Case Details\'!B2:B{last_row},"{mod}",\'Test Case Details\'!H2:H{last_row},"Low")', 4),
        ])

    # Sheet 2: Test Case Details
    details_rows: list[list] = [[
        ("Test Case ID", 2),
        ("Module", 2),
        ("Sub-Feature", 2),
        ("Test Case Title", 2),
        ("Preconditions", 2),
        ("Test Steps", 2),
        ("Expected Result", 2),
        ("Priority", 2),
        ("Automation Type", 2),
        ("Status", 2),
        ("Target Element / Route", 2),
    ]]
    for c in cases:
        details_rows.append([
            (c["id"], 3),
            (c["module"], 0),
            (c["sub"], 0),
            (c["title"], 0),
            (c["pre"], 0),
            (c["steps"], 0),
            (c["expected"], 0),
            (c["priority"], 0),
            (c["auto"], 0),
            (c["status"], 0),
            (c["target"], 0),
        ])

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="4">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="14"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FF1E1E2F"/><name val="Calibri"/></font>'
        '</fonts>'
        '<fills count="4">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF6C63FF"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF27293D"/></patternFill></fill>'
        '</fills>'
        '<borders count="2">'
        '<border><left/><right/><top/><bottom/><diagonal/></border>'
        '<border><left style="thin"><color rgb="FFD0D0D0"/></left><right style="thin"><color rgb="FFD0D0D0"/></right>'
        '<top style="thin"><color rgb="FFD0D0D0"/></top><bottom style="thin"><color rgb="FFD0D0D0"/></bottom><diagonal/></border>'
        '</borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="5">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0"/>'
        '<xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0"/>'
        '<xf numFmtId="0" fontId="3" fillId="0" borderId="1" xfId="0"/>'
        '<xf numFmtId="1" fontId="0" fillId="0" borderId="1" xfId="0"/>'
        '</cellXfs>'
        '</styleSheet>'
    )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '</Types>'
    )

    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets>'
        '<sheet name="Summary" sheetId="1" r:id="rId1"/>'
        '<sheet name="Test Case Details" sheetId="2" r:id="rId2"/>'
        '</sheets>'
        '</workbook>'
    )

    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )

    sheet1_xml = sheet_xml_from_rows(summary_rows, col_widths=[34, 16, 36, 14, 14, 14], freeze_row=0)
    sheet2_xml = sheet_xml_from_rows(
        details_rows,
        col_widths=[14, 22, 18, 52, 28, 42, 46, 12, 22, 12, 24],
        freeze_row=1,
        auto_filter_ref=f"A1:K{last_row}",
    )

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1_xml)
        zf.writestr("xl/worksheets/sheet2.xml", sheet2_xml)

    return total


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PayPilot_E2E_Test_Cases_Report.xlsx")
    count = generate_xlsx(out)
    print(f"Generated {out} with {count} test cases.")

