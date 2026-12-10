"""
Generates PayPilot_Appium_E2E_Test_Cases_Report.xlsx with:
  - Sheet 1: Summary (KPIs & Module-wise breakdown with live Excel formulas)
  - Sheet 2: Test Case Details (340 comprehensive Flutter mobile app E2E test cases)

Uses only Python standard library (zipfile + xml) so it runs with zero external dependencies.
"""

from __future__ import annotations

import os
import zipfile
from datetime import datetime
from xml.sax.saxutils import escape


def col_letter(idx: int) -> str:
    res = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        res.append(chr(65 + rem))
    return "".join(reversed(res))


def build_appium_test_cases() -> list[dict]:
    """Return 340 structured Appium E2E test cases for PayPilot Flutter Mobile App."""
    cases: list[dict] = []

    def add(module: str, sub: str, title: str, pre: str, steps: str, expected: str,
            priority: str = "High", platform: str = "Android / iOS",
            auto: str = "Automated (Appium)", status: str = "Ready",
            screen: str = "LoginScreen") -> None:
        tc_id = f"APP-TC-{len(cases) + 1:03d}"
        cases.append({
            "id": tc_id,
            "module": module,
            "sub": sub,
            "title": title,
            "pre": pre,
            "steps": steps,
            "expected": expected,
            "priority": priority,
            "platform": platform,
            "auto": auto,
            "status": status,
            "screen": screen,
        })

    # 1. SplashScreen & App Launch (20)
    splash_items = [
        "Cold launch app displays SplashScreen with dark #1E1E2F background",
        "SplashScreen loads Google Fonts Outfit typography cleanly",
        "Unauthenticated user transitions from SplashScreen to LoginScreen",
        "Authenticated user with valid token transitions directly to DashboardScreen",
        "Expired token on launch clears session and routes to LoginScreen",
        "Warm resume from background preserves current screen state",
        "App launch under slow network shows loading indicator without ANR",
        "App launch in Airplane mode routes gracefully to LoginScreen or offline banner",
        "Android back button on LoginScreen exits app cleanly without crash",
        "iOS swipe-back gesture disabled on root LoginScreen",
        "App icon and launcher label 'PayPilot' render correctly on Android launcher",
        "App icon and bundle display name 'PayPilot' render on iOS home screen",
        "Android status bar and navigation bar contrast matches dark theme",
        "iOS SafeArea insets prevent notch/Dynamic Island overlap on SplashScreen",
        "Deep-link or notification launch resumes without duplicate SplashScreen",
        "Force-close and relaunch preserves persisted SharedPreferences session",
        "App launch with system font scale 1.3x does not clip Splash text",
        "App launch in landscape orientation centers Splash content",
        "No debug banner shown (debugShowCheckedModeBanner: false)",
        "ApiService.loadSession() completes before initial route decision",
    ]
    for idx, t in enumerate(splash_items, 1):
        add("Splash & Launch", f"Splash-{idx:02d}", t, "App installed on device/emulator", "Launch app via Appium driver", "App initializes cleanly and routes to expected screen", "High", "Android / iOS", "Automated (Appium)", "Ready", "SplashScreen")

    # 2. LoginScreen UI & Authentication (35)
    login_items = [
        "LoginScreen displays 'Welcome back' heading and 'Sign in to PayPilot' subtitle",
        "Email TextField uses TextInputType.emailAddress keyboard",
        "Password TextField obscures input characters (obscureText: true)",
        "Tapping Email field opens soft keyboard without overlapping Sign In button",
        "SingleChildScrollView scrolls form cleanly when keyboard is open on small screens",
        "Valid email and password logs in and replaces route with DashboardScreen",
        "Wrong password displays redAccent inline error message",
        "Unregistered email displays inline error message",
        "Empty email submission shows error and keeps user on LoginScreen",
        "Empty password submission shows error and keeps user on LoginScreen",
        "Whitespace around email is trimmed before API call",
        "Sign In button disables and shows CircularProgressIndicator while loading",
        "Double-tapping Sign In during loading does not send duplicate requests",
        "Network timeout during login displays readable error and re-enables Sign In",
        "Tapping 'New to PayPilot? Create account' navigates to RegisterScreen",
        "SQL injection string in email field fails safely without app crash",
        "XSS payload in email field renders safely if echoed in error",
        "Backend unreachable (10.0.2.2:8000 down) displays connection error",
        "Switching from User A to User B via logout & login loads User B data",
        "Keyboard 'Done' action on password field dismisses keyboard cleanly",
        "Dark mode surface and #6C63FF primary button styling matches Material 3 spec",
        "Long email address scrolls horizontally inside Email TextField",
        "Paste email from clipboard into Email TextField works on Android & iOS",
        "Paste password from clipboard into Password TextField works",
        "Rotate device to landscape on LoginScreen preserves entered email/password",
        "Rotate back to portrait preserves form state",
        "Font scaling 1.5x keeps Sign In button label readable",
        "TalkBack / VoiceOver reads Email, Password, and Sign In labels accurately",
        "Password with special characters (!@#$%^&*) authenticates properly",
        "Case-sensitive password mismatch is rejected",
        "Tapping outside TextFields dismisses keyboard or keeps focus stable",
        "Back navigation from Dashboard after login does not return to LoginScreen",
        "Repeated failed login attempts do not freeze UI",
        "401 response clears stored token and returns to LoginScreen",
        "LoginScreen SafeArea respects bottom gesture bar on Android 14 / iOS 17",
    ]
    for idx, t in enumerate(login_items, 1):
        add("Login & Auth", f"Login-{idx:02d}", t, "App on LoginScreen", "Interact with LoginScreen widgets", "Expected auth behavior and UI state verified", "Critical", "Android / iOS", "Automated (Appium)", "Ready", "LoginScreen")

    # 3. RegisterScreen & Onboarding (30)
    reg_items = [
        "RegisterScreen AppBar displays 'Create Account' with back button",
        "Full Name, Email, Phone (+91), and Password (min 6 chars) fields render",
        "Phone field opens numeric/phone keyboard (TextInputType.phone)",
        "Email field opens email keyboard (TextInputType.emailAddress)",
        "Password field masks characters (obscureText: true)",
        "Valid registration creates user and clears stack to DashboardScreen",
        "Duplicate email registration shows redAccent error message",
        "Password shorter than 6 chars rejected with error",
        "Invalid email format rejected with error",
        "Empty Full Name handled gracefully",
        "Empty Phone number handled gracefully",
        "Register button shows CircularProgressIndicator while submitting",
        "Register button disables during active API request",
        "Leading/trailing spaces trimmed from Name, Email, and Phone",
        "+91 prefixed phone number accepted and stored",
        "10-digit Indian mobile number accepted and stored",
        "Special characters in Full Name (e.g. hyphen, apostrophe) accepted",
        "Unicode / Devanagari characters in Full Name accepted",
        "Back button on RegisterScreen returns to LoginScreen",
        "Rotating device on RegisterScreen preserves entered form values",
        "Scrolling RegisterScreen with keyboard open reaches Register button",
        "Network failure during registration shows error and keeps form values",
        "Newly registered user sees 'Complete your financial profile' card on Dashboard",
        "Newly registered user cannot press Back to return to RegisterScreen",
        "Newly registered session persists after app restart",
        "Double-tap on Register button prevented while loading",
        "64-char password registers and logs in successfully",
        "Plus-addressed email (user+app@paypilot.in) registers cleanly",
        "TalkBack / VoiceOver announces all 4 input labels",
        "RegisterScreen respects SafeArea on notched devices",
    ]
    for idx, t in enumerate(reg_items, 1):
        add("Registration", f"Reg-{idx:02d}", t, "App on RegisterScreen", "Fill registration fields and tap Register", "Account created or validation error displayed cleanly", "High", "Android / iOS", "Automated (Appium)", "Ready", "RegisterScreen")

    # 4. DashboardScreen & Bottom NavigationBar (35)
    dash_items = [
        "DashboardScreen renders Material 3 NavigationBar with 5 destinations",
        "NavigationBar labels read Dashboard, Transactions, Assistant, Insights, Profile",
        "Initial selectedIndex is 0 (Dashboard tab)",
        "Tapping Transactions tab switches body to TransactionsScreen",
        "Tapping Assistant tab switches body to AiAssistantScreen",
        "Tapping Insights tab switches body to InsightsScreen",
        "Tapping Profile tab switches body to ProfileScreen",
        "Tapping Dashboard tab returns to _HomeTab",
        "AppBar displays 'PayPilot' title and SMS Review icon button",
        "Tapping SMS Review icon navigates to SmsReviewScreen",
        "Incomplete profile warning card displays when profile_incomplete is true",
        "Incomplete profile warning card hides once profile is completed",
        "KPI card 'This Month Spending' displays ₹ formatted amount",
        "KPI card 'Monthly Budget' displays ₹ formatted amount",
        "KPI card 'Remaining Balance' displays ₹ formatted amount",
        "KPI card 'Health Score' displays X/100 score",
        "Category distribution chart renders inside constrained LayoutBuilder width",
        "6-month spending trend bar chart renders without overflow",
        "Pull-to-refresh (RefreshIndicator) reloads dashboard data",
        "Loading spinner displays while fetching /dashboard",
        "Latest transactions section displays recent items on Dashboard",
        "Indian numbering format (₹1,25,000) renders accurately",
        "Dashboard scrolls smoothly from top KPIs to bottom cards",
        "Small 320px width screen has zero RenderFlex overflow errors",
        "Large tablet 800px+ width scales chartWidth cleanly",
        "State preserved or refreshed cleanly when switching tabs",
        "Tapping Back from pushed SmsReviewScreen returns to Dashboard",
        "Offline error during pull-to-refresh recovers without crash",
        "Zero-transaction user sees clean empty chart/list states",
        "CREDIT transactions do not increase 'This Month Spending'",
        "DEBIT transactions increase 'This Month Spending' after refresh",
        "Dark card background (#27293D) with 16px rounded corners applied",
        "NavigationBar background matches #27293D surface color",
        "AppBar SMS Review tooltip 'SMS Review' exposed to accessibility",
        "Landscape orientation scrolls all Dashboard cards without clipping",
    ]
    for idx, t in enumerate(dash_items, 1):
        add("Dashboard & Nav", f"Dash-{idx:02d}", t, "Logged in on DashboardScreen", "Inspect Dashboard widgets and tap NavigationBar items", "KPIs, charts, and tab navigation work smoothly", "High", "Android / iOS", "Automated (Appium)", "Ready", "DashboardScreen")

    # 5. TransactionsScreen (35)
    tx_items = [
        "TransactionsScreen loads user's transaction list",
        "Add Transaction button/dialog opens transaction creation form",
        "Create DEBIT transaction with Merchant, Amount, UPI method",
        "Create CREDIT transaction with type CREDIT",
        "Auto-categorize assigns category when none selected",
        "Manual category selection saves chosen category",
        "Select Card payment method and save transaction",
        "Select Cash payment method and save transaction",
        "Select Bank Transfer payment method and save transaction",
        "Pick custom transaction date via DatePicker",
        "Add optional notes to transaction",
        "Edit existing transaction updates merchant and amount",
        "Delete transaction removes item from list and updates backend",
        "Swipe or tap delete confirmation works cleanly",
        "Search transactions by merchant name filters list",
        "Filter transactions by category narrows list",
        "Filter transactions by date range",
        "Clear search/filters restores full list",
        "Decimal amount (e.g. 249.75) displays accurately in ₹",
        "Large amount (e.g. 250000) formats with Indian commas",
        "Empty merchant or invalid amount shows validation feedback",
        "Zero or negative amount rejected",
        "Pull-to-refresh reloads transactions from API",
        "Scrolling long list of 50+ transactions stays 60fps smooth",
        "CREDIT transaction badge/color distinguishes from DEBIT",
        "Swiggy merchant auto-categorizes as Food",
        "Uber merchant auto-categorizes as Transport",
        "Amazon merchant auto-categorizes as Shopping",
        "Apollo Pharmacy auto-categorizes as Health",
        "Empty transaction state displays helpful prompt",
        "New transaction immediately reflects on Dashboard after tab switch",
        "Deleted transaction immediately reflects on Dashboard after tab switch",
        "Keyboard numeric pad opens for Amount input",
        "Transactions list handles long merchant names with ellipsis/wrap",
        "Portrait/landscape rotation preserves filter state",
    ]
    for idx, t in enumerate(tx_items, 1):
        add("Transactions", f"MobTX-{idx:02d}", t, "Logged in, Transactions tab", "Perform transaction CRUD and filtering", "Transaction list and backend sync accurately", "High", "Android / iOS", "Automated (Appium)", "Ready", "TransactionsScreen")

    # 6. AiAssistantScreen (25)
    ai_items = [
        "AiAssistantScreen loads existing chat history from /chat/history",
        "Send natural language query ('How much did I spend this month?')",
        "Send expense logging message ('spent 250 on coffee at Starbucks')",
        "Assistant reply bubble renders below user message bubble",
        "Empty message send is prevented",
        "Whitespace-only message send is prevented",
        "TextField clears immediately after tapping Send",
        "Chat list auto-scrolls to newest message",
        "Loading/typing indicator displays while waiting for reply",
        "Expense logged via chat appears in TransactionsScreen",
        "Expense logged via chat updates Dashboard Spending KPI",
        "Long multi-line prompt wraps cleanly inside chat bubble",
        "Special characters and ₹ symbol render properly",
        "Chat history persists after closing and reopening app",
        "Offline/error response shows graceful fallback message",
        "Keyboard opens without hiding input bar",
        "Tapping Send with keyboard open submits and keeps UI aligned",
        "Ask about remaining budget returns accurate figure",
        "Ask for savings recommendation returns actionable tip",
        "Multiple rapid queries queue/resolve in order",
        "XSS/HTML strings in chat render as plain text",
        "Chat screen works in offline rule-based backend mode",
        "Accessibility labels present on message input and Send button",
        "Landscape orientation keeps chat input bar docked at bottom",
        "Chat history is isolated per logged-in user",
    ]
    for idx, t in enumerate(ai_items, 1):
        add("AI Assistant", f"AI-{idx:02d}", t, "Logged in, Assistant tab", "Type prompt and tap Send", "Assistant responds and persists chat history", "High", "Android / iOS", "Automated (Appium)", "Ready", "AiAssistantScreen")

    # 7. Insights, Prediction, Affordability, Tips & Friend Ledger (55)
    ins_items = [
        ("InsightsScreen", "InsightsScreen displays links/cards for Prediction, Affordability, Savings Tips, and Friend Ledger"),
        ("InsightsScreen", "Tapping Overspending Prediction navigates to PredictionScreen"),
        ("InsightsScreen", "Tapping Can I Afford? navigates to AffordabilityScreen"),
        ("InsightsScreen", "Tapping Savings Tips navigates to SavingsTipsScreen"),
        ("InsightsScreen", "Tapping Friend Ledger navigates to FriendLedgerScreen"),
        ("PredictionScreen", "PredictionScreen loads 30-day daily average in ₹"),
        ("PredictionScreen", "PredictionScreen displays projected month-end and weekly spending"),
        ("PredictionScreen", "PredictionScreen displays Low/Medium/High risk badge"),
        ("PredictionScreen", "PredictionScreen displays warning message text"),
        ("PredictionScreen", "PredictionScreen handles zero-transaction user without crash"),
        ("PredictionScreen", "Back button from PredictionScreen returns to InsightsScreen"),
        ("AffordabilityScreen", "AffordabilityScreen renders query input and Check button"),
        ("AffordabilityScreen", "Submitting 'Buy ₹30,000 laptop in 2 months' returns verdict"),
        ("AffordabilityScreen", "Affordable item shows positive recommendation"),
        ("AffordabilityScreen", "Unaffordable item shows caution/not recommended warning"),
        ("AffordabilityScreen", "Empty affordability query shows validation prompt"),
        ("AffordabilityScreen", "AffordabilityScreen displays savings goals and reminders"),
        ("AffordabilityScreen", "Numeric/₹ text in affordability query parses cleanly"),
        ("SavingsTipsScreen", "SavingsTipsScreen loads personalized savings tips list"),
        ("SavingsTipsScreen", "SavingsTipsScreen displays AI insights when available"),
        ("SavingsTipsScreen", "SavingsTipsScreen pull-to-refresh reloads tips"),
        ("SavingsTipsScreen", "SavingsTipsScreen handles empty tips gracefully"),
        ("FriendLedgerScreen", "FriendLedgerScreen displays Bank Balance, Friends' Money, My Own Money KPIs"),
        ("FriendLedgerScreen", "FriendLedgerScreen displays Reconciliation difference and badge"),
        ("FriendLedgerScreen", "Add Friend Person dialog creates friend with opening balance"),
        ("FriendLedgerScreen", "New friend appears in Friend Ledger list"),
        ("FriendLedgerScreen", "Tag transaction as MINE updates My Own Money"),
        ("FriendLedgerScreen", "Tag transaction as PERSON updates Friends' Money"),
        ("FriendLedgerScreen", "Tag transaction as SHARED splits 50/50"),
        ("FriendLedgerScreen", "Disclaimer note on ledger estimation is visible"),
        ("FriendLedgerScreen", "Negative opening balance (owed to friend) displays properly"),
        ("FriendLedgerScreen", "Zero opening balance friend creation succeeds"),
        ("FriendLedgerScreen", "Reconciliation recalculates after tagging transaction"),
        ("FriendLedgerScreen", "Back button returns to InsightsScreen"),
        ("InsightsScreen", "InsightsScreen layout adapts cleanly on small Android screens"),
        ("PredictionScreen", "Adding large expense shifts risk level toward Medium/High"),
        ("AffordabilityScreen", "Completing financial profile updates affordability calculation"),
        ("SavingsTipsScreen", "Setting monthly budget tailors savings tips"),
        ("FriendLedgerScreen", "Multiple friends tracked with independent balances"),
        ("FriendLedgerScreen", "Friend list persists across app restart"),
        ("InsightsScreen", "All sub-screen AppBars display clear titles and back arrows"),
        ("PredictionScreen", "Pull-to-refresh updates prediction values"),
        ("AffordabilityScreen", "Keyboard dismisses when tapping Check Affordability"),
        ("FriendLedgerScreen", "Bulk tag multiple selected transactions at once"),
        ("FriendLedgerScreen", "Bulk tag without selection shows friendly message"),
        ("InsightsScreen", "Dark theme consistency across all Insights sub-screens"),
        ("PredictionScreen", "Landscape mode scrolls PredictionScreen cleanly"),
        ("AffordabilityScreen", "Landscape mode scrolls AffordabilityScreen cleanly"),
        ("SavingsTipsScreen", "Long tip text wraps without clipping"),
        ("FriendLedgerScreen", "Horizontal/vertical scroll works for wide ledger tables"),
        ("InsightsScreen", "TalkBack / VoiceOver reads all navigation cards"),
        ("PredictionScreen", "Offline error shows retry option"),
        ("AffordabilityScreen", "Offline error shows retry option"),
        ("SavingsTipsScreen", "Offline error shows retry option"),
        ("FriendLedgerScreen", "Data isolated per authenticated user"),
    ]
    for idx, (scr, t) in enumerate(ins_items, 1):
        add("Insights & Ledger", f"Ins-{idx:02d}", t, f"Logged in, {scr}", f"Navigate to {scr} and interact", "Screen data loads and updates accurately", "Medium", "Android / iOS", "Automated (Appium)", "Ready", scr)

    # 8. SmsReviewScreen & Platform SMS Permissions (35)
    sms_items = [
        ("Android", "SmsReviewScreen opens from Dashboard AppBar SMS icon"),
        ("Android", "Android READ_SMS permission prompt handled when requested"),
        ("Android", "Granting SMS permission updates status label on ProfileScreen"),
        ("Android", "Denying SMS permission shows graceful fallback & manual entry option"),
        ("iOS", "iOS shows unsupported/disabled SMS reading notice per Apple policy"),
        ("iOS", "iOS users guided to manual transaction entry or bank linking"),
        ("Android / iOS", "SMS Simulator / paste SMS parses HDFC debit message"),
        ("Android / iOS", "SMS Simulator parses SBI UPI debit message"),
        ("Android / iOS", "SMS Simulator parses ICICI credit card message"),
        ("Android / iOS", "Credit/refund SMS parses as CREDIT type"),
        ("Android / iOS", "Low-confidence SMS appears in Pending SMS Review Queue"),
        ("Android / iOS", "Pending queue displays review reason and raw SMS text"),
        ("Android / iOS", "Editing merchant/amount/category in queue and confirming saves transaction"),
        ("Android / iOS", "Confirmed SMS item disappears from pending queue"),
        ("Android / iOS", "OTP SMS is filtered out and not added as expense"),
        ("Android / iOS", "Promotional bank SMS is ignored"),
        ("Android / iOS", "Duplicate SMS reference ID is not double-imported"),
        ("Android / iOS", "Empty SMS input shows validation message"),
        ("Android / iOS", "Confirmed SMS transaction updates Dashboard KPIs"),
        ("Android / iOS", "Confirmed SMS transaction appears in TransactionsScreen"),
        ("Android / iOS", "SMS privacy policy text is displayed clearly"),
        ("Android / iOS", "Pull-to-refresh reloads pending SMS queue"),
        ("Android / iOS", "Empty pending queue shows clean empty state"),
        ("Android", "Background/on-device SMS scan respects Google Play policy scope"),
        ("Android", "Permanently denied SMS permission offers App Settings redirect"),
        ("Android / iOS", "Rs. / INR / ₹ currency formats all parse accurately"),
        ("Android / iOS", "Comma-separated amounts (Rs 18,400.00) parse accurately"),
        ("Android / iOS", "Long SMS body wraps cleanly without horizontal overflow"),
        ("Android / iOS", "Back navigation from SmsReviewScreen returns to Dashboard"),
        ("Android / iOS", "Offline error while confirming SMS preserves queue item"),
        ("Android / iOS", "Pending queue persists across app restart"),
        ("Android / iOS", "Special characters in merchant extracted from UPI ID handled"),
        ("Android / iOS", "Date extracted from SMS maps to YYYY-MM-DD"),
        ("Android / iOS", "TalkBack / VoiceOver reads pending SMS fields and Confirm button"),
        ("Android / iOS", "Landscape orientation scrolls SmsReviewScreen cleanly"),
    ]
    for idx, (plat, t) in enumerate(sms_items, 1):
        add("SMS & Permissions", f"MobSMS-{idx:02d}", t, "Logged in, SmsReviewScreen", "Test SMS permission or parse/confirm SMS", "Platform-appropriate SMS behavior and queue sync", "High", plat, "Automated (Appium)", "Ready", "SmsReviewScreen")

    # 9. ProfileScreen, Banks & Logout (35)
    prof_items = [
        "ProfileScreen displays user's name and email in top card",
        "ProfileScreen loads existing Monthly Income, Fixed Expenses, Emergency Fund, Monthly Budget",
        "All 4 financial profile TextFields open numeric keyboard",
        "Updating financial profile and tapping 'Save Financial Profile' shows 'Profile updated' SnackBar",
        "Saved profile values persist after switching tabs and returning",
        "Saved profile values persist after app restart",
        "Completing profile removes incomplete profile warning on Dashboard",
        "Updated Monthly Budget reflects on Dashboard KPI immediately",
        "Empty or non-numeric profile input handled gracefully without crash",
        "Decimal values in profile fields handled properly",
        "Large numbers (e.g. 1000000) in Emergency Fund save accurately",
        "ProfileScreen displays SMS permission status label",
        "Linked Bank Accounts section lists connected banks",
        "Adding a new bank account updates bank list and Friend Ledger Bank Balance",
        "Tapping Logout clears JWT token and user session",
        "Tapping Logout navigates to LoginScreen and clears navigation back stack",
        "Pressing Android back button after Logout does not re-enter DashboardScreen",
        "Re-logging in after Logout loads fresh profile data",
        "Pull-to-refresh or reload on ProfileScreen fetches latest profile",
        "Keyboard does not obscure 'Save Financial Profile' button when scrolling",
        "Portrait to landscape rotation preserves unsaved profile edits",
        "Offline error when saving profile displays error SnackBar",
        "Long user name/email wraps or ellipsizes cleanly in ListTile",
        "Logout button uses redAccent styling for clear visual distinction",
        "Primary Save button uses #6C63FF background and white text",
        "401 Unauthorized on ProfileScreen redirects to LoginScreen",
        "ProfileScreen scrolls smoothly on 4.7-inch small screens",
        "Accessibility TalkBack/VoiceOver reads all profile TextField labels",
        "ProfileScreen SafeArea prevents bottom navigation overlap",
        "Rapid multiple taps on Save Financial Profile handled cleanly",
        "Clearing Monthly Budget to 0 updates Dashboard to 'Not set' / ₹0",
        "Switching accounts after Logout displays new user's name/email on ProfileScreen",
        "Network timeout on ProfileScreen load recovers gracefully",
        "SMS Review shortcut from ProfileScreen (if present) navigates cleanly",
        "App version / privacy info renders without layout overflow",
    ]
    for idx, t in enumerate(prof_items, 1):
        add("Profile & Logout", f"Prof-{idx:02d}", t, "Logged in, Profile tab", "Edit profile, check banks, or tap Logout", "Profile persists and Logout clears session cleanly", "High", "Android / iOS", "Automated (Appium)", "Ready", "ProfileScreen")

    # 10. Device Compatibility, Network & Resilience (35)
    res_items = [
        ("Android", "Test app on Android API 34 (Android 14) emulator"),
        ("Android", "Test app on Android API 30 (Android 11) emulator"),
        ("iOS", "Test app on iOS 17 iPhone 15 simulator"),
        ("iOS", "Test app on iOS 16 iPhone SE (small screen) simulator"),
        ("Android / iOS", "App recovers cleanly when Wi-Fi/mobile data drops and reconnects"),
        ("Android / iOS", "App handles HTTP 500 Internal Server Error without crashing"),
        ("Android / iOS", "App handles malformed JSON response gracefully"),
        ("Android / iOS", "Memory usage stays stable after 20+ tab switches"),
        ("Android / iOS", "App backgrounded for 5 minutes resumes without lost token"),
        ("Android / iOS", "System dark/light mode toggle does not break forced dark theme"),
        ("Android / iOS", "Device font size set to Largest maintains readable UI"),
        ("Android / iOS", "Slow 3G network throttling shows loading spinners appropriately"),
        ("Android", "Android hardware back button navigation works across all pushed screens"),
        ("iOS", "iOS edge-swipe back gesture works on Register, Prediction, SMS Review screens"),
        ("Android / iOS", "App handles rapid orientation changes (portrait <-> landscape)"),
        ("Android / iOS", "Split-screen / multi-window mode on Android tablet renders cleanly"),
        ("Android / iOS", "No unhandled Flutter red-screen errors in release or debug mode"),
        ("Android / iOS", "Clipboard copy/paste works in all TextFields"),
        ("Android / iOS", "Emoji input in transaction notes or chat does not crash"),
        ("Android / iOS", "Non-English locale device settings still format ₹ (en_IN) currency"),
        ("Android / iOS", "Token expiry mid-session redirects cleanly to LoginScreen"),
        ("Android / iOS", "Concurrent API calls on Dashboard do not cause setState-after-dispose"),
        ("Android / iOS", "Pull-to-refresh gesture cancels cleanly if released early"),
        ("Android / iOS", "Long press on buttons does not trigger unintended actions"),
        ("Android / iOS", "App permissions revoked from OS Settings handled on resume"),
        ("Android / iOS", "Low storage condition does not crash SharedPreferences read"),
        ("Android / iOS", "Appium UiAutomator2 session attaches and resets app cleanly"),
        ("iOS", "Appium XCUITest session launches and interacts with Flutter semantics"),
        ("Android / iOS", "Screenshot capture on test failure saves valid PNG"),
        ("Android / iOS", "Appium page source XML tree exposes expected accessibility labels"),
        ("Android / iOS", "Tap targets meet minimum 48x48dp accessibility touch size"),
        ("Android / iOS", "Color contrast meets WCAG AA on #1E1E2F and #27293D surfaces"),
        ("Android / iOS", "No sensitive JWT or password logged to device console/logcat"),
        ("Android / iOS", "HTTP baseUrl points to 10.0.2.2:8000 on Android emulator"),
        ("Android / iOS", "End-to-end smoke flow (Register -> Profile -> Tx -> Chat -> Logout) passes"),
    ]
    for idx, (plat, t) in enumerate(res_items, 1):
        add("Device & Resilience", f"Res-{idx:02d}", t, "Appium session active", "Execute device/network/accessibility scenario", "App remains stable, responsive, and accessible", "Medium", plat, "Automated (Appium)", "Ready", "Global / App")

    assert len(cases) >= 300, f"Expected >= 300 cases, got {len(cases)}"
    return cases


def sheet_xml_from_rows(rows: list[list], col_widths: list[float] | None = None,
                        freeze_row: int = 1, auto_filter_ref: str | None = None) -> str:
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
    cases = build_appium_test_cases()
    total = len(cases)
    last_row = total + 1

    modules: list[str] = []
    for c in cases:
        if c["module"] not in modules:
            modules.append(c["module"])

    summary_rows: list[list] = [
        [("PayPilot Mobile App (Flutter) — Appium E2E Test Suite Summary", 1)],
        [("Generated At", 3), (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 0)],
        [("Target Application", 3), ("PayPilot Flutter Mobile App (Android UiAutomator2 / iOS XCUITest)", 0)],
        [("Appium Script", 3), ("appium-tests/tests/app-e2e-tests.js", 0)],
        [],
        [("Overall Test Suite Metrics", 2), ("Count", 2), ("Notes", 2)],
        [("Total Test Cases", 3), (f"=COUNTA('Test Case Details'!A2:A{last_row})", 4), ("Minimum required: 300", 0)],
        [("Critical Priority", 3), (f'=COUNTIF(\'Test Case Details\'!H2:H{last_row},"Critical")', 4), ("Auth & Core Security Flows", 0)],
        [("High Priority", 3), (f'=COUNTIF(\'Test Case Details\'!H2:H{last_row},"High")', 4), ("Primary Mobile E2E Flows", 0)],
        [("Medium Priority", 3), (f'=COUNTIF(\'Test Case Details\'!H2:H{last_row},"Medium")', 4), ("Secondary & Resilience Cases", 0)],
        [("Automated (Appium)", 3), (f'=COUNTIF(\'Test Case Details\'!J2:J{last_row},"Automated (Appium)")', 4), ("Covered in Appium E2E Suite", 0)],
        [],
        [("Module-Wise Breakdown", 2), ("Total Cases", 2), ("Critical", 2), ("High", 2), ("Medium", 2)],
    ]
    for mod in modules:
        summary_rows.append([
            (mod, 3),
            (f'=COUNTIF(\'Test Case Details\'!B2:B{last_row},"{mod}")', 4),
            (f'=COUNTIFS(\'Test Case Details\'!B2:B{last_row},"{mod}",\'Test Case Details\'!H2:H{last_row},"Critical")', 4),
            (f'=COUNTIFS(\'Test Case Details\'!B2:B{last_row},"{mod}",\'Test Case Details\'!H2:H{last_row},"High")', 4),
            (f'=COUNTIFS(\'Test Case Details\'!B2:B{last_row},"{mod}",\'Test Case Details\'!H2:H{last_row},"Medium")', 4),
        ])

    details_rows: list[list] = [[
        ("Test Case ID", 2),
        ("Module", 2),
        ("Sub-Feature", 2),
        ("Test Case Title", 2),
        ("Preconditions", 2),
        ("Test Steps", 2),
        ("Expected Result", 2),
        ("Priority", 2),
        ("Platform", 2),
        ("Automation Type", 2),
        ("Status", 2),
        ("Target Screen", 2),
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
            (c["platform"], 0),
            (c["auto"], 0),
            (c["status"], 0),
            (c["screen"], 0),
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
        '<Relationships xmlns="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )

    sheet1_xml = sheet_xml_from_rows(summary_rows, col_widths=[34, 16, 38, 14, 14], freeze_row=0)
    sheet2_xml = sheet_xml_from_rows(
        details_rows,
        col_widths=[14, 22, 18, 52, 26, 40, 44, 12, 16, 20, 12, 20],
        freeze_row=1,
        auto_filter_ref=f"A1:L{last_row}",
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
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PayPilot_Appium_E2E_Test_Cases_Report.xlsx")
    count = generate_xlsx(out)
    print(f"Generated {out} with {count} test cases.")

