(function () {
  const isStaticHost = window.location.hostname.endsWith('github.io');
  const customApi = localStorage.getItem('paypilot_api_base') || '';
  if (!isStaticHost || customApi) return;

  const origFetch = window.fetch.bind(window);
  const KEY = 'paypilot_static_db_v3';

  function defaultState() {
    const today = new Date();
    const iso = (d) => d.toISOString().slice(0, 10);
    const d0 = new Date(today);
    return {
      profile: { monthly_income: 80000, fixed_expenses: 20000, emergency_fund: 90000, monthly_budget: 45000, savings_goal: 15000 },
      categories: ['Food', 'Bills', 'Travel', 'Shopping', 'Entertainment', 'Medical', 'Education', 'Rent', 'EMI', 'Income', 'Other'],
      budgets: [
        { id: 1, category: 'Food', limit_amount: 5000, spent: 1619, status: 'OK' },
      ],
      banks: [{ id: 1, bank_name: 'BOB', account_number_mask: '24870100022483', balance: 30000 }],
      transactions: [
        { id: 398, transaction_date: '2026-12-20', merchant: 'Salary', category: 'Other', tx_type: 'CREDIT', amount: 80000, payment_method: 'UPI', notes: '', owner_type: 'MINE', ledger_person_id: null, split_percent: 50 },
        { id: 397, transaction_date: '2026-12-20', merchant: 'Amazon', category: 'Entertainment', tx_type: 'DEBIT', amount: 649, payment_method: 'UPI', notes: '', owner_type: 'MINE', ledger_person_id: null, split_percent: 50 },
        { id: 396, transaction_date: '2026-12-20', merchant: 'Amazon', category: 'Shopping', tx_type: 'DEBIT', amount: 6500, payment_method: 'UPI', notes: '', owner_type: 'MINE', ledger_person_id: null, split_percent: 50 },
        { id: 395, transaction_date: '2026-12-20', merchant: 'Apollo pharmacy', category: 'Medical', tx_type: 'DEBIT', amount: 1800, payment_method: 'UPI', notes: '', owner_type: 'MINE', ledger_person_id: null, split_percent: 50 },
        { id: 394, transaction_date: '2026-12-20', merchant: 'Swiggy', category: 'Food', tx_type: 'DEBIT', amount: 1200, payment_method: 'UPI', notes: '', owner_type: 'MINE', ledger_person_id: null, split_percent: 50 },
        { id: 13, transaction_date: '2026-12-18', merchant: 'shopping', category: 'Other', tx_type: 'DEBIT', amount: 1500, payment_method: 'UPI', notes: '', owner_type: 'MINE', ledger_person_id: null, split_percent: 50 },
        { id: 9, transaction_date: '2026-12-12', merchant: 'SHIVSAGAR Veg  Restaurant', category: 'Food', tx_type: 'DEBIT', amount: 419, payment_method: 'UPI', notes: 'Receipt scan (4 items, tax ₹32.95)', owner_type: null, ledger_person_id: null, split_percent: 50 },
        { id: 4, transaction_date: '2026-12-06', merchant: 'sowmya', category: 'Other', tx_type: 'DEBIT', amount: 100, payment_method: 'UPI', notes: '', owner_type: 'PERSON', ledger_person_id: 1, split_percent: 100 },
        { id: 8, transaction_date: '2026-02-12', merchant: 'janu', category: 'Bills', tx_type: 'DEBIT', amount: 100, payment_method: 'UPI', notes: '', owner_type: 'MINE', ledger_person_id: null, split_percent: 50 },
        { id: 5, transaction_date: '2026-02-12', merchant: 'sowmya', category: 'Income', tx_type: 'CREDIT', amount: 10000, payment_method: 'UPI', notes: '', owner_type: 'PERSON', ledger_person_id: 1, split_percent: 100 },
      ],
      people: [
        { id: 1, name: 'sowmya', opening_balance: 10000, opening_date: '2026-02-12', total_credits: 10000, total_debits: 100, balance: 19900, overdraft_warning: null },
        { id: 2, name: 'Janu', opening_balance: 5000, opening_date: '2026-02-12', total_credits: 0, total_debits: 0, balance: 5000, overdraft_warning: null },
      ],
      goals: [
        { id: 1, item_name: 'Iphone Pro M X. So This. It Costs Round', target_amount: 180000, saved_amount: 0, target_months: 13, status: 'ACTIVE' },
        { id: 2, item_name: 'Scooty. It Costs Upto Kh', target_amount: 100000, saved_amount: 0, target_months: 8, status: 'ACTIVE' },
      ],
      reminders: [],
      safety: {
        target_months: 6,
        essential_categories: ['Bills', 'Medical', 'Education', 'Food', 'Rent', 'EMI'],
        emergency_pot_balance: 30000,
        emergency_mode: true,
      },
      alerts: [
        { id: 1, trigger_key: 'runway_under_3m', alert_date: iso(d0), severity: 'high', title: 'Emergency Runway Under 3 Months', message: 'Current savings cover 1.7 months of essentials (below 3.0 months).', is_read: false },
        { id: 2, trigger_key: 'fund_below_50pct', alert_date: iso(d0), severity: 'moderate', title: 'Emergency Fund Below 50% of Target', message: 'Emergency fund is below 50% of your 6-month target.', is_read: false },
      ],
      chat: [{ role: 'assistant', message: 'Hi! Loaded your PayPilot snapshot on GitHub Pages.' }],
      nextId: 400,
    };
  }

  function load() {
    try {
      const raw = localStorage.getItem(KEY);
      if (raw) return JSON.parse(raw);
    } catch (_) {}
    const st = defaultState();
    save(st);
    return st;
  }
  function save(st) { localStorage.setItem(KEY, JSON.stringify(st)); }
  function jsonResp(data, status = 200) {
    return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
  }

  function computeSafety(st) {
    const spent = st.transactions.filter(t => t.tx_type !== 'CREDIT').reduce((s, t) => s + Number(t.amount || 0), 0);
    const essSet = new Set((st.safety.essential_categories || []).map(c => c.toLowerCase()));
    const essSpend = st.transactions.filter(t => t.tx_type !== 'CREDIT' && essSet.has((t.category || '').toLowerCase())).reduce((s, t) => s + Number(t.amount || 0), 0);
    const monthlyEss = Math.max(1, Number(st.profile.fixed_expenses || 0) + essSpend);
    const pot = Number(st.safety.emergency_pot_balance || 0);
    const peopleBal = (st.people || []).reduce((s, p) => s + Number(p.balance || 0), 0);
    const cash = Math.max(0, Number(st.profile.emergency_fund || 0) - peopleBal);
    const avail = cash + pot;
    const runwayM = Number((avail / monthlyEss).toFixed(2));
    const target = Number((st.safety.target_months * monthlyEss).toFixed(2));
    const pct = target > 0 ? Math.min(100, Number(((avail / target) * 100).toFixed(1))) : 0;
    const score = Math.max(5, Math.min(95, Math.round(runwayM >= 6 ? 18 : 35 + (6 - runwayM) * 8)));
    const level = score <= 24 ? 'Low' : score <= 49 ? 'Moderate' : score <= 74 ? 'High' : 'Critical';
    return {
      status: 'OK',
      runway: {
        my_cash: cash, emergency_pot: pot, available_savings: avail, monthly_essentials: monthlyEss,
        target_months: st.safety.target_months, runway_months: runwayM, runway_days: Math.round(runwayM * 30),
        emergency_fund_target: target, emergency_fund_progress_pct: pct, emergency_fund_gap: Math.max(0, target - avail),
        emergency_mode: !!st.safety.emergency_mode,
      },
      risk: {
        status: 'OK', score, level,
        factors: [{ key: 'runway', label: 'Emergency Runway', points: Math.min(30, Math.round(score * 0.5)), max_points: 30, reason: `Your savings cover ${runwayM} months of essentials.` }],
        how_to_lower_risk: [{ factor: 'Emergency Runway', points_gainable: 15, action: 'Contribute to your Emergency Pot toward 6 months of essentials.' }],
      },
      forecast: {
        spent_so_far: spent, monthly_budget: Number(st.profile.monthly_budget || 0), budget_exceed_probability: 0.22,
        low_balance_date: null, model_used: 'run_rate', mae: 1728, mape: 3.92,
        confidence_note: 'Interactive GitHub Pages preview mode (browser localStorage).',
        disclaimer: 'This is a suggestion based on your PayPilot data, not financial advice.',
        month_end: { low: Math.round(spent * 1.1), expected: Math.round(spent * 1.35), high: Math.round(spent * 1.65) },
      },
      alerts: st.alerts,
      disclaimer: 'This is a suggestion based on your PayPilot data, not financial advice.',
    };
  }

  window.fetch = async function (input, init = {}) {
    const rawUrl = typeof input === 'string' ? input : input.url;
    const u = new URL(rawUrl, window.location.origin);
    let path = u.pathname;
    const parts = path.split('/').filter(Boolean);
    if (parts.length && parts[0] === 'SPIC-9-') path = '/' + parts.slice(1).join('/');
    if (!path.startsWith('/')) path = '/' + path;
    const method = (init.method || 'GET').toUpperCase();
    const body = init.body ? (() => { try { return JSON.parse(init.body); } catch (_) { return {}; } })() : {};

    if (/\.(html|js|css|svg|png|json)$/i.test(path) || path === '/') {
      return origFetch(input, init);
    }

    const st = load();
    if (path === '/login' || path === '/register') {
      const email = body.email || 'demo@paypilot.in';
      const name = body.name || email.split('@')[0];
      return jsonResp({ access_token: 'gh-pages-demo-token', name, email, user_id: 1 }, path === '/register' ? 201 : 200);
    }
    if (path === '/dashboard') {
      const spent = st.transactions.filter(t => t.tx_type !== 'CREDIT').reduce((s, t) => s + Number(t.amount || 0), 0);
      const cats = {};
      st.transactions.filter(t => t.tx_type !== 'CREDIT').forEach(t => { cats[t.category] = (cats[t.category] || 0) + Number(t.amount || 0); });
      return jsonResp({
        profile_incomplete: false, this_month_spending: spent, monthly_budget: st.profile.monthly_budget,
        remaining_balance: Math.max(0, st.profile.monthly_budget - spent), financial_health_score: 78,
        latest_transactions: st.transactions.slice(0, 5),
        category_distribution: Object.entries(cats).map(([category, amount]) => ({ category, amount })),
        six_month_trend: [{ month: 'Prev', amount: Math.round(spent * 0.9) }, { month: 'Current', amount: spent }],
      });
    }
    if (path === '/prediction') {
      const spent = st.transactions.filter(t => t.tx_type !== 'CREDIT').reduce((s, t) => s + Number(t.amount || 0), 0);
      return jsonResp({ risk_level: 'Low', daily_average: Math.round(spent / 15), projected_month_end: Math.round(spent * 1.4), projected_weekly: Math.round(spent * 0.5), warning_message: 'You are on track within your monthly budget.' });
    }
    if (path === '/savings-tips') {
      return jsonResp({ tips: [{ tip: 'Keep trimming non-essential Shopping by 15% to boost your Emergency Pot.' }] });
    }
    if (path === '/api/categories') {
      if (method === 'POST' && body.name) {
        if (!st.categories.includes(body.name)) st.categories.push(body.name);
        save(st);
        return jsonResp({ categories: st.categories }, 201);
      }
      return jsonResp({ categories: st.categories });
    }
    if (path === '/transactions') {
      if (method === 'GET') return jsonResp(st.transactions);
      if (method === 'POST') {
        const tx = { id: st.nextId++, ...body, category: body.category || 'Other', transaction_date: body.transaction_date || new Date().toISOString().slice(0, 10) };
        st.transactions.unshift(tx);
        save(st);
        return jsonResp(tx, 201);
      }
    }
    if (path.startsWith('/transactions/') && method === 'PUT') {
      const id = Number(path.split('/').pop());
      st.transactions = st.transactions.map(t => t.id === id ? { ...t, ...body } : t);
      save(st);
      return jsonResp({ ok: true });
    }
    if (path.startsWith('/transactions/') && method === 'DELETE') {
      const id = Number(path.split('/').pop());
      st.transactions = st.transactions.filter(t => t.id !== id);
      save(st);
      return jsonResp({ ok: true });
    }
    if (path === '/api/profile/finance') {
      if (method === 'GET') return jsonResp(st.profile);
      if (method === 'PUT') { st.profile = { ...st.profile, ...body }; save(st); return jsonResp(st.profile); }
    }
    if (path === '/bank-accounts') {
      if (method === 'GET') return jsonResp(st.banks);
      if (method === 'POST') { const b = { id: st.nextId++, ...body }; st.banks.push(b); save(st); return jsonResp(b, 201); }
    }
    if (path === '/budgets') {
      if (method === 'GET') return jsonResp(st.budgets);
      if (method === 'POST') {
        const b = { id: st.nextId++, category: body.category, limit_amount: Number(body.limit_amount || 0), spent: 0, status: 'OK' };
        st.budgets.push(b);
        save(st);
        return jsonResp(b, 201);
      }
    }
    if (path === '/chat/history') return jsonResp(st.chat);
    if (path === '/chat' && method === 'POST') {
      const reply = 'GitHub Pages preview: Your spending and Safety Center data are saved locally in your browser.';
      st.chat.push({ role: 'user', message: body.message || '' }, { role: 'assistant', message: reply });
      save(st);
      return jsonResp({ reply });
    }
    if (path === '/api/receipts/parse' && method === 'POST') {
      const txt = body.ocr_text || '';
      const m = txt.match(/(\d+(?:\.\d{1,2})?)/g);
      const total = m ? Number(m[m.length - 1]) : 250;
      return jsonResp({ merchant: (txt.split('\n')[0] || 'Receipt Store').trim(), grand_total: total, total_amount: total, date: new Date().toISOString().slice(0, 10), category: 'Food', items: [], taxes: [], confidence: { merchant: 0.85, grand_total: 0.9 }, raw_text: txt });
    }
    if (path === '/api/receipts/save' && method === 'POST') {
      const tx = { id: st.nextId++, transaction_date: body.bill_date || new Date().toISOString().slice(0, 10), merchant: body.shop_name || 'Receipt', category: body.category || 'Food', tx_type: 'DEBIT', amount: Number(body.total_amount || 0), payment_method: body.payment_method || 'UPI' };
      st.transactions.unshift(tx);
      save(st);
      return jsonResp(tx, 201);
    }
    if (path === '/api/safety/summary') return jsonResp(computeSafety(st));
    if (path === '/api/safety/risk/history') {
      const s = computeSafety(st);
      return jsonResp({ history: [{ date: new Date().toISOString().slice(0, 10), score: s.risk.score, level: s.risk.level }] });
    }
    if (path === '/api/safety/settings' && method === 'PUT') {
      if (body.target_months) st.safety.target_months = Number(body.target_months);
      save(st);
      return jsonResp(st.safety);
    }
    if (path === '/api/safety/pot/contribute' && method === 'POST') {
      st.safety.emergency_pot_balance += Number(body.amount || 0);
      save(st);
      return jsonResp(computeSafety(st).runway);
    }
    if (path === '/api/safety/pot/withdraw' && method === 'POST') {
      const amt = Number(body.amount || 0);
      if (amt > st.safety.emergency_pot_balance) return jsonResp({ detail: 'Insufficient emergency pot balance.' }, 400);
      st.safety.emergency_pot_balance -= amt;
      st.transactions.unshift({ id: st.nextId++, transaction_date: new Date().toISOString().slice(0, 10), merchant: `Emergency Withdrawal (${body.reason})`, category: 'Emergency', tx_type: 'DEBIT', amount: amt, payment_method: 'Bank' });
      save(st);
      return jsonResp({ runway: computeSafety(st).runway, category: 'Emergency' });
    }
    if (path === '/api/safety/emergency-mode' && method === 'POST') {
      st.safety.emergency_mode = !!body.enabled;
      save(st);
      return jsonResp(computeSafety(st));
    }
    if (path === '/api/safety/emergency-plan') {
      const s = computeSafety(st);
      return jsonResp({
        emergency_mode: s.runway.emergency_mode, essentials_only_monthly_budget: s.runway.monthly_essentials,
        daily_spending_limit: Math.round(s.runway.my_cash / 30), runway_before_cuts: s.runway.runway_months,
        runway_after_50_pct_cuts: Number((s.runway.runway_months + 0.1).toFixed(2)),
        runway_after_100_pct_cuts: Number((s.runway.runway_months + 0.2).toFixed(2)),
        non_essential_cuts: [{ category: 'Shopping', save_50_pct: 1225, save_100_pct: 2450 }],
        upcoming_bills: [],
      });
    }
    if (path === '/api/safety/need-cash' && method === 'POST') {
      const reqAmt = Number(body.amount || 0);
      const days = Math.max(1, Number(body.deadline_days || 7));
      const pot = Number(st.safety.emergency_pot_balance || 0);
      const cuts = Math.round(2450 * Math.min(1, days / 30));
      const usePot = Math.min(reqAmt, pot);
      const useCuts = Math.min(reqAmt - usePot, cuts);
      const short = Math.max(0, reqAmt - usePot - useCuts);
      return jsonResp({
        deadline_summary: `Over ${days} day(s): up to ₹${cuts} from non-essential cuts.`,
        sources_in_order: [
          { source: 'Emergency Pot', available: pot, allocated: usePot },
          { source: 'My Savings Above 1 Month of Essentials', available: 0, allocated: 0 },
          { source: `Non-Essential Cuts (${days}d prorated)`, available: cuts, allocated: useCuts },
        ],
        remaining_shortfall: short,
        neutral_next_steps: ['Talk to family for temporary support.', 'Ask your employer for an advance.', 'Check active insurance claims.'],
      });
    }
    if (path.startsWith('/api/safety/alerts/') && path.endsWith('/read')) {
      const id = Number(path.split('/')[4]);
      st.alerts.forEach(a => { if (a.id === id) a.is_read = true; });
      save(st);
      return jsonResp({ ok: true });
    }
    if (path === '/api/affordability/check' && method === 'POST') {
      return jsonResp({ verdict: 'YES_NOW', explanation: 'Preview check complete. This is a suggestion, not financial advice.', numbers: {} });
    }
    if (path === '/api/affordability/goals') {
      if (method === 'POST') {
        const g = { id: st.nextId++, ...body, saved_amount: 0, status: 'ACTIVE' };
        st.goals.push(g);
        save(st);
        return jsonResp(g, 201);
      }
      return jsonResp(st.goals);
    }
    if (path === '/api/affordability/reminders/due') return jsonResp(st.reminders || []);
    if (path === '/api/ledger/summary') {
      const bankBal = st.banks.reduce((s, b) => s + Number(b.balance || 0), 0);
      const peopleBal = st.people.reduce((s, p) => s + Number(p.balance || 0), 0);
      return jsonResp({ bank_balance: bankBal, total_people_balance: peopleBal, user_own_money: bankBal - peopleBal, difference: 0, unassigned_count: 0, reconciled: true, people: st.people });
    }
    if (path === '/api/ledger/people' && method === 'POST') {
      const p = { id: st.nextId++, name: body.name, opening_balance: Number(body.opening_balance || 0), opening_date: body.opening_date || new Date().toISOString().slice(0, 10), total_credits: 0, total_debits: 0, balance: Number(body.opening_balance || 0), overdraft_warning: null };
      st.people.push(p);
      save(st);
      return jsonResp(p, 201);
    }
    if (path === '/statements/summary' || path === '/statements/export') {
      const m = u.searchParams.get('month');
      const y = u.searchParams.get('year');
      const cat = u.searchParams.get('category');
      const pm = u.searchParams.get('payment_method');
      const rows = st.transactions.filter(t => {
        const dt = String(t.transaction_date || '');
        if (y && !dt.startsWith(String(y))) return false;
        if (m && dt.slice(5, 7) !== String(m).padStart(2, '0')) return false;
        if (cat && t.category !== cat) return false;
        if (pm && t.payment_method !== pm) return false;
        return true;
      });
      if (path === '/statements/export') {
        const csv = ['Date,Merchant,Category,Method,Type,Owner,Amount']
          .concat(rows.map(t => `${t.transaction_date},"${t.merchant}",${t.category},${t.payment_method},${t.tx_type},${t.owner_type || 'MINE'},${t.amount}`))
          .join('\n');
        return new Response(csv, { status: 200, headers: { 'Content-Type': 'text/csv' } });
      }
      const debits = rows.filter(t => t.tx_type !== 'CREDIT');
      const credits = rows.filter(t => t.tx_type === 'CREDIT');
      const totalSpending = debits.reduce((s, t) => s + Number(t.amount || 0), 0);
      const totalCredits = credits.reduce((s, t) => s + Number(t.amount || 0), 0);
      const cats = {};
      const merch = {};
      debits.forEach(t => {
        cats[t.category] = (cats[t.category] || 0) + Number(t.amount || 0);
        merch[t.merchant] = (merch[t.merchant] || 0) + Number(t.amount || 0);
      });
      const topEntry = Object.entries(merch).sort((a, b) => b[1] - a[1])[0];
      return jsonResp({
        total_spending: totalSpending,
        total_credits: totalCredits,
        transaction_count: rows.length,
        top_merchant: topEntry ? topEntry[0] : '—',
        category_breakdown: Object.entries(cats).map(([category, amount]) => ({ category, amount })),
        transactions: rows,
      });
    }
    return jsonResp({ ok: true });
  };
})();
