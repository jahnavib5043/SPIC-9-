import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';

class SafetyCenterScreen extends StatefulWidget {
  const SafetyCenterScreen({super.key});

  @override
  State<SafetyCenterScreen> createState() => _SafetyCenterScreenState();
}

class _SafetyCenterScreenState extends State<SafetyCenterScreen> {
  Map<String, dynamic>? _summary;
  Map<String, dynamic>? _plan;
  Map<String, dynamic>? _needCash;
  bool _loading = true;
  final _potCtrl = TextEditingController();
  final _needAmtCtrl = TextEditingController();
  final _needDaysCtrl = TextEditingController(text: '7');
  String _withdrawReason = 'Medical';

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _potCtrl.dispose();
    _needAmtCtrl.dispose();
    _needDaysCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final api = context.read<ApiService>();
      final results = await Future.wait([
        api.getSafetySummary(),
        api.getEmergencyPlan(),
      ]);
      if (mounted) {
        setState(() {
          _summary = results[0];
          _plan = results[1];
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Color _levelColor(String level) {
    switch (level.toLowerCase()) {
      case 'low':
        return const Color(0xFF34D399);
      case 'moderate':
        return const Color(0xFFFBBF24);
      case 'high':
        return const Color(0xFFFB923C);
      case 'critical':
        return const Color(0xFFFB7185);
      default:
        return const Color(0xFFFBBF24);
    }
  }

  Future<void> _withdraw() async {
    final amt = double.tryParse(_potCtrl.text) ?? 0;
    if (amt <= 0) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF0B241F),
        title: const Text('Confirm Emergency Withdrawal'),
        content: Text('Withdraw ${formatInr(amt)} for "$_withdrawReason"? This will be saved as an Emergency transaction.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Confirm')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    try {
      await context.read<ApiService>().withdrawEmergencyPot(amt, _withdrawReason);
      _potCtrl.clear();
      _load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Safety Center'),
          backgroundColor: Colors.transparent,
          bottom: const TabBar(
            indicatorColor: Color(0xFFF3D078),
            labelColor: Color(0xFFF3D078),
            unselectedLabelColor: Colors.white60,
            tabs: [
              Tab(text: 'Risk & Pot'),
              Tab(text: 'Forecast'),
              Tab(text: 'Emergency'),
            ],
          ),
        ),
        body: SafeArea(
          child: _loading || _summary == null
              ? const Center(child: CircularProgressIndicator())
              : Column(
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
                      child: _buildHeaderCard(),
                    ),
                    Expanded(
                      child: TabBarView(
                        children: [
                          RefreshIndicator(
                            onRefresh: _load,
                            child: ListView(
                              padding: const EdgeInsets.all(16),
                              children: [
                                _buildRiskCard(),
                                const SizedBox(height: 12),
                                _buildRunwayCard(),
                              ],
                            ),
                          ),
                          RefreshIndicator(
                            onRefresh: _load,
                            child: ListView(
                              padding: const EdgeInsets.all(16),
                              children: [
                                _buildForecastCard(),
                                const SizedBox(height: 12),
                                _buildAlertsCard(),
                              ],
                            ),
                          ),
                          RefreshIndicator(
                            onRefresh: _load,
                            child: ListView(
                              padding: const EdgeInsets.all(16),
                              children: [
                                _buildEmergencyPlanCard(),
                                const SizedBox(height: 12),
                                _buildNeedCashCard(),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 4, 16, 10),
                      child: Text(
                        (_summary!['disclaimer'] ?? 'This is a suggestion based on your PayPilot data, not financial advice.').toString(),
                        style: const TextStyle(fontSize: 11, color: Colors.white54),
                        textAlign: TextAlign.center,
                      ),
                    ),
                  ],
                ),
        ),
      ),
    );
  }

  Widget _buildHeaderCard() {
    final rw = (_summary!['runway'] as Map?) ?? {};
    final emOn = rw['emergency_mode'] == true;
    return Card(
      child: SwitchListTile(
        title: const Text('Emergency Mode', style: TextStyle(fontWeight: FontWeight.bold)),
        subtitle: Text(emOn ? 'ACTIVE — Essentials-only budget & paused goals' : 'OFF — Normal tracking'),
        value: emOn,
        activeColor: const Color(0xFFFB7185),
        onChanged: (val) async {
          await context.read<ApiService>().toggleEmergencyMode(val);
          _load();
        },
      ),
    );
  }

  Widget _buildRiskCard() {
    final rk = (_summary!['risk'] as Map?) ?? {};
    if (rk['status'] == 'NEED_MORE_INFO') {
      return Card(
        color: Colors.amber.withOpacity(0.15),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('NEED_MORE_INFO', style: TextStyle(fontWeight: FontWeight.bold, color: Colors.amber)),
              const SizedBox(height: 6),
              Text((rk['explanation'] ?? '').toString()),
            ],
          ),
        ),
      );
    }
    final score = (rk['score'] as num?)?.toInt() ?? 0;
    final level = (rk['level'] ?? 'Moderate').toString();
    final color = _levelColor(level);
    final factors = (rk['factors'] as List?) ?? [];
    final actions = (rk['how_to_lower_risk'] as List?) ?? [];

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text('Financial Risk Score', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                Chip(label: Text('$level ($score/100)', style: TextStyle(color: color, fontWeight: FontWeight.bold)), backgroundColor: color.withOpacity(0.15)),
              ],
            ),
            const SizedBox(height: 8),
            LinearProgressIndicator(value: (score / 100.0).clamp(0.0, 1.0), color: color, backgroundColor: Colors.white12),
            const SizedBox(height: 10),
            ...factors.where((f) => ((f['points'] as num?) ?? 0) > 0).take(4).map(
                  (f) => Padding(
                    padding: const EdgeInsets.only(bottom: 4),
                    child: Text('• ${f['label']} (+${f['points']}/${f['max_points']}): ${f['reason']}', style: const TextStyle(fontSize: 13, color: Colors.white70)),
                  ),
                ),
            if (actions.isNotEmpty) ...[
              const SizedBox(height: 10),
              const Text('How to lower your risk', style: TextStyle(fontWeight: FontWeight.w600)),
              ...actions.take(3).map(
                    (a) => Text('• -${a['points_gainable']} pts: ${a['action']}', style: const TextStyle(fontSize: 12, color: Color(0xFF34D399))),
                  ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildRunwayCard() {
    final rw = (_summary!['runway'] as Map?) ?? {};
    final pct = ((rw['emergency_fund_progress_pct'] as num?)?.toDouble() ?? 0) / 100.0;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Emergency Runway & Pot', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text('${rw['runway_months'] ?? 0} months (${rw['runway_days'] ?? 0} days)', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: Color(0xFFF3D078))),
            Text('Pot: ${formatInr(rw['emergency_pot'] ?? 0)} | Target: ${formatInr(rw['emergency_fund_target'] ?? 0)} | Gap: ${formatInr(rw['emergency_fund_gap'] ?? 0)}', style: const TextStyle(fontSize: 12, color: Colors.white70)),
            const SizedBox(height: 8),
            LinearProgressIndicator(value: pct.clamp(0.0, 1.0), color: const Color(0xFF34D399), backgroundColor: Colors.white12),
            const SizedBox(height: 12),
            TextField(controller: _potCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Pot Amount (₹)')),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: ElevatedButton(
                    onPressed: () async {
                      final amt = double.tryParse(_potCtrl.text) ?? 0;
                      if (amt <= 0) return;
                      await context.read<ApiService>().contributeEmergencyPot(amt);
                      _potCtrl.clear();
                      _load();
                    },
                    child: const Text('+ Contribute'),
                  ),
                ),
                const SizedBox(width: 8),
                DropdownButton<String>(
                  value: _withdrawReason,
                  dropdownColor: const Color(0xFF0B241F),
                  items: const ['Medical', 'Job loss', 'Urgent travel', 'Other']
                      .map((r) => DropdownMenuItem(value: r, child: Text(r)))
                      .toList(),
                  onChanged: (v) => setState(() => _withdrawReason = v ?? 'Medical'),
                ),
                const SizedBox(width: 8),
                OutlinedButton(onPressed: _withdraw, child: const Text('Withdraw')),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildForecastCard() {
    final fc = (_summary!['forecast'] as Map?) ?? {};
    final me = (fc['month_end'] as Map?) ?? {};
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Monthly Spending Prediction', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text('Expected: ${formatInr(me['expected'] ?? 0)}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Color(0xFFF3D078))),
            Text('80% Range: ${formatInr(me['low'] ?? 0)} – ${formatInr(me['high'] ?? 0)}', style: const TextStyle(fontSize: 13, color: Colors.white70)),
            if ((fc['monthly_budget'] as num? ?? 0) > 0)
              Text('Budget: ${formatInr(fc['monthly_budget'])} (Exceed prob: ${((fc['budget_exceed_probability'] ?? 0) * 100).round()}%)', style: const TextStyle(fontSize: 13, color: Colors.white70)),
            if (fc['low_balance_date'] != null)
              Text('Low-balance date: ${fc['low_balance_date']}', style: const TextStyle(fontSize: 13, color: Color(0xFFFB923C))),
            ExpansionTile(
              tilePadding: EdgeInsets.zero,
              title: const Text('How was this calculated?', style: TextStyle(fontSize: 13, color: Color(0xFFF3D078))),
              children: [
                Text('Model: ${fc['model_used']} | MAE: ${formatInr(fc['mae'] ?? 0)} | MAPE: ${fc['mape'] ?? 0}%\n${fc['confidence_note'] ?? ''}', style: const TextStyle(fontSize: 12, color: Colors.white70)),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildAlertsCard() {
    final alerts = (_summary!['alerts'] as List?) ?? [];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Safety Alerts', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            if (alerts.isEmpty)
              const Text('No alerts triggered.', style: TextStyle(color: Colors.white54))
            else
              ...alerts.take(6).map((a) {
                final sev = (a['severity'] ?? 'moderate').toString();
                return ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text('[${sev.toUpperCase()}] ${a['title']}', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: _levelColor(sev))),
                  subtitle: Text('${a['message']}', style: const TextStyle(fontSize: 12)),
                  trailing: a['is_read'] == true
                      ? const Icon(Icons.done, size: 16, color: Colors.white38)
                      : TextButton(
                          onPressed: () async {
                            await context.read<ApiService>().markSafetyAlertRead(a['id']);
                            _load();
                          },
                          child: const Text('Read'),
                        ),
                );
              }),
          ],
        ),
      ),
    );
  }

  Widget _buildEmergencyPlanCard() {
    final p = _plan ?? {};
    final cuts = (p['non_essential_cuts'] as List?) ?? [];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Emergency Plan', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text('Daily Limit: ${formatInr(p['daily_spending_limit'] ?? 0)}/day', style: const TextStyle(fontWeight: FontWeight.w600, color: Color(0xFF34D399))),
            Text('Runway: ${p['runway_before_cuts'] ?? 0} mo → ${p['runway_after_50_pct_cuts'] ?? 0} mo (50% cuts) / ${p['runway_after_100_pct_cuts'] ?? 0} mo (100% cuts)', style: const TextStyle(fontSize: 12, color: Colors.white70)),
            const SizedBox(height: 6),
            ...cuts.take(4).map((c) => Text('• ${c['category']}: 50% saves ${formatInr(c['save_50_pct'])} | 100% saves ${formatInr(c['save_100_pct'])}', style: const TextStyle(fontSize: 12, color: Colors.white70))),
          ],
        ),
      ),
    );
  }

  Widget _buildNeedCashCard() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('I Need Cash Now', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(child: TextField(controller: _needAmtCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Amount (₹)'))),
                const SizedBox(width: 8),
                SizedBox(width: 90, child: TextField(controller: _needDaysCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Days'))),
              ],
            ),
            const SizedBox(height: 8),
            ElevatedButton(
              onPressed: () async {
                final amt = double.tryParse(_needAmtCtrl.text) ?? 0;
                final days = int.tryParse(_needDaysCtrl.text) ?? 7;
                if (amt <= 0) return;
                final res = await context.read<ApiService>().calculateNeedCash(amt, days);
                if (mounted) setState(() => _needCash = res);
              },
              child: const Text('Calculate'),
            ),
            if (_needCash != null) ...[
              const SizedBox(height: 8),
              if ((_needCash!['deadline_summary'] ?? '').toString().isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Text(_needCash!['deadline_summary'].toString(), style: const TextStyle(fontSize: 12, color: Color(0xFFF3D078))),
                ),
              ...((_needCash!['sources_in_order'] as List?) ?? []).map((s) => Text('• ${s['source']}: ${formatInr(s['allocated'])} (of ${formatInr(s['available'])})', style: const TextStyle(fontSize: 12))),
              Text('Remaining Shortfall: ${formatInr(_needCash!['remaining_shortfall'] ?? 0)}', style: const TextStyle(fontWeight: FontWeight.bold, color: Color(0xFFFB923C))),
            ],
          ],
        ),
      ),
    );
  }
}

