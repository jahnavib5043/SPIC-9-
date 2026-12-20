import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import '../widgets/sync_status_chip.dart';
import 'affordability_screen.dart';
import 'ai_assistant_screen.dart';
import 'friend_ledger_screen.dart';
import 'insights_screen.dart';
import 'prediction_screen.dart';
import 'profile_screen.dart';
import 'receipt_scanner_screen.dart';
import 'safety_center_screen.dart';
import 'savings_tips_screen.dart';
import 'transactions_screen.dart';

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  int _idx = 0;

  void _openMoreSheet() {
    showModalBottomSheet(
      context: context,
      backgroundColor: const Color(0xFF0B241F),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
      ),
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
          child: Wrap(
            runSpacing: 8,
            children: [
              Center(
                child: Container(
                  width: 40,
                  height: 4,
                  margin: const EdgeInsets.only(bottom: 10),
                  decoration: BoxDecoration(
                    color: Colors.white24,
                    borderRadius: BorderRadius.circular(999),
                  ),
                ),
              ),
              ListTile(
                leading: const Icon(Icons.shield_rounded, color: Color(0xFF34D399)),
                title: const Text('Safety Center'),
                onTap: () {
                  Navigator.pop(ctx);
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const SafetyCenterScreen()));
                },
              ),
              ListTile(
                leading: const Icon(Icons.group_rounded, color: Color(0xFF34D399)),
                title: const Text('Friend Ledger'),
                onTap: () {
                  Navigator.pop(ctx);
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const FriendLedgerScreen()));
                },
              ),
              ListTile(
                leading: const Icon(Icons.person_rounded, color: Color(0xFFF3D078)),
                title: const Text('Profile & Banks'),
                onTap: () {
                  Navigator.pop(ctx);
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const ProfileScreen()));
                },
              ),
              ListTile(
                leading: const Icon(Icons.auto_awesome_rounded, color: Color(0xFF34D399)),
                title: const Text('AI Assistant'),
                onTap: () {
                  Navigator.pop(ctx);
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const AiAssistantScreen()));
                },
              ),
              ListTile(
                leading: const Icon(Icons.trending_up_rounded, color: Color(0xFFF3D078)),
                title: const Text('Predictions & Savings Tips'),
                onTap: () {
                  Navigator.pop(ctx);
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const PredictionScreen()));
                },
              ),
              ListTile(
                leading: const Icon(Icons.lightbulb_outline_rounded, color: Color(0xFF34D399)),
                title: const Text('Savings Tips'),
                onTap: () {
                  Navigator.pop(ctx);
                  Navigator.push(context, MaterialPageRoute(builder: (_) => const SavingsTipsScreen()));
                },
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      const _HomeTab(),
      const TransactionsScreen(),
      const AffordabilityScreen(),
      const ReceiptScannerScreen(),
      const InsightsScreen(),
    ];
    return Scaffold(
      body: pages[_idx],
      bottomNavigationBar: NavigationBar(
        backgroundColor: const Color(0xFF061A17),
        indicatorColor: const Color(0x28D4AF37),
        selectedIndex: _idx,
        onDestinationSelected: (i) {
          if (i == 4) {
            _openMoreSheet();
            return;
          }
          setState(() => _idx = i);
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home_rounded, color: Color(0xFFF3D078)),
            label: 'Home',
          ),
          NavigationDestination(
            icon: Icon(Icons.swap_horiz_rounded),
            selectedIcon: Icon(Icons.swap_horiz_rounded, color: Color(0xFFF3D078)),
            label: 'Txns',
          ),
          NavigationDestination(
            icon: Icon(Icons.currency_rupee_rounded),
            selectedIcon: Icon(Icons.currency_rupee_rounded, color: Color(0xFFF3D078)),
            label: 'Afford',
          ),
          NavigationDestination(
            icon: Icon(Icons.receipt_long_outlined),
            selectedIcon: Icon(Icons.receipt_long_rounded, color: Color(0xFFF3D078)),
            label: 'Tools',
          ),
          NavigationDestination(
            icon: Icon(Icons.more_horiz_rounded),
            selectedIcon: Icon(Icons.more_horiz_rounded, color: Color(0xFFF3D078)),
            label: 'More',
          ),
        ],
      ),
    );
  }
}

class _HomeTab extends StatefulWidget {
  const _HomeTab();

  @override
  State<_HomeTab> createState() => _HomeTabState();
}

class _HomeTabState extends State<_HomeTab> {
  Map<String, dynamic>? _dash;
  Map<String, dynamic>? _safety;
  bool _loading = true;
  int _lastSyncGen = -1;
  ApiService? _api;

  @override
  void initState() {
    super.initState();
    _api = context.read<ApiService>();
    _lastSyncGen = _api!.syncGeneration;
    _api!.addListener(_onSyncChanged);
    _load();
  }

  @override
  void dispose() {
    _api?.removeListener(_onSyncChanged);
    super.dispose();
  }

  void _onSyncChanged() {
    if (!mounted || _api == null) return;
    if (_api!.syncGeneration != _lastSyncGen) {
      _lastSyncGen = _api!.syncGeneration;
      _load();
    }
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final api = context.read<ApiService>();
      final data = await api.getDashboard();
      Map<String, dynamic>? safety;
      try {
        safety = await api.getSafetySummary();
      } catch (_) {}
      if (mounted) {
        setState(() {
          _dash = data;
          _safety = safety;
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final screenW = MediaQuery.of(context).size.width;
    final api = context.watch<ApiService>();
    return Scaffold(
      appBar: AppBar(
        title: const Text('PayPilot'),
        backgroundColor: Colors.transparent,
        actions: [
          const Padding(
            padding: EdgeInsets.only(right: 10),
            child: Center(child: SyncStatusChip()),
          ),
        ],
      ),
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () async {
            await api.syncNow();
            await _load();
          },
          child: _loading || _dash == null
              ? const Center(child: CircularProgressIndicator())
              : LayoutBuilder(
                  builder: (context, constraints) {
                    final chartWidth = (constraints.maxWidth - 48).clamp(240.0, screenW);
                    final categories = (_dash!['category_distribution'] as List?) ?? [];
                    final trend = (_dash!['six_month_trend'] as List?) ?? [];
                    final maxTrend = trend.fold<double>(
                      1.0,
                      (m, e) => ((e['amount'] as num?)?.toDouble() ?? 0.0) > m
                          ? (e['amount'] as num).toDouble()
                          : m,
                    );

                    return ListView(
                      padding: const EdgeInsets.all(16),
                      children: [
                        if (_safety != null)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 10),
                            child: ActionChip(
                              avatar: const Icon(Icons.shield_rounded, size: 18, color: Color(0xFFF3D078)),
                              label: Text(
                                _safety!['risk']?['status'] == 'NEED_MORE_INFO'
                                    ? 'Safety Risk: NEED_MORE_INFO'
                                    : 'Safety Risk: ${_safety!['risk']?['level'] ?? 'Low'} (${_safety!['risk']?['score'] ?? 0}/100)',
                              ),
                              backgroundColor: const Color(0xFF0B241F),
                              onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const SafetyCenterScreen())),
                            ),
                          ),
                        if (_dash!['profile_incomplete'] == true)
                          Card(
                            color: Colors.amber.withOpacity(0.18),
                            child: const ListTile(
                              leading: Icon(Icons.warning_amber_rounded, color: Colors.amber),
                              title: Text('Complete your financial profile'),
                              subtitle: Text('Add income, fixed expenses & emergency fund in Profile.'),
                            ),
                          ),
                        _kpi('This Month Spending', formatInr(_dash!['this_month_spending'] ?? 0)),
                        _kpi('Monthly Budget', formatInr(_dash!['monthly_budget'] ?? 0)),
                        _kpi('Remaining Balance', formatInr(_dash!['remaining_balance'] ?? 0)),
                        _kpi('Financial Health Score', '${_dash!['financial_health_score'] ?? 0}/100'),
                        const SizedBox(height: 12),
                        if (categories.isNotEmpty)
                          Card(
                            child: Padding(
                              padding: const EdgeInsets.all(14),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  const Text('Category Breakdown', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                                  const SizedBox(height: 10),
                                  ...categories.take(5).map((c) {
                                    final pct = ((c['percentage'] as num?)?.toDouble() ?? 0.0) / 100.0;
                                    return Padding(
                                      padding: const EdgeInsets.only(bottom: 8),
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Row(
                                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                            children: [
                                              Text(c['category'] ?? ''),
                                              Text(formatInr(c['amount'] ?? 0)),
                                            ],
                                          ),
                                          const SizedBox(height: 4),
                                          SizedBox(
                                            width: chartWidth,
                                            child: LinearProgressIndicator(
                                              value: pct.clamp(0.0, 1.0),
                                              minHeight: 8,
                                              borderRadius: BorderRadius.circular(6),
                                            ),
                                          ),
                                        ],
                                      ),
                                    );
                                  }),
                                ],
                              ),
                            ),
                          ),
                        if (trend.isNotEmpty)
                          Card(
                            child: Padding(
                              padding: const EdgeInsets.all(14),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  const Text('6-Month Trend', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                                  const SizedBox(height: 12),
                                  SizedBox(
                                    width: chartWidth,
                                    height: 120,
                                    child: Row(
                                      crossAxisAlignment: CrossAxisAlignment.end,
                                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                      children: trend.map((m) {
                                        final amt = (m['amount'] as num?)?.toDouble() ?? 0.0;
                                        final h = (amt / maxTrend * 80).clamp(6.0, 80.0);
                                        return Expanded(
                                          child: Column(
                                            mainAxisAlignment: MainAxisAlignment.end,
                                            children: [
                                              Container(
                                                height: h,
                                                margin: const EdgeInsets.symmetric(horizontal: 4),
                                                decoration: BoxDecoration(
                                                  color: const Color(0xFF6C63FF),
                                                  borderRadius: BorderRadius.circular(6),
                                                ),
                                              ),
                                              const SizedBox(height: 6),
                                              Text(
                                                (m['month'] ?? '').toString().split(' ').first,
                                                style: const TextStyle(fontSize: 11, color: Colors.white70),
                                              ),
                                            ],
                                          ),
                                        );
                                      }).toList(),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        const SizedBox(height: 8),
                        const Text('AI Insights', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                        const SizedBox(height: 6),
                        ...((_dash!['ai_insights'] as List?) ?? []).map(
                          (i) => Card(child: ListTile(leading: const Icon(Icons.auto_awesome, color: Color(0xFF00F2FE)), title: Text(i.toString()))),
                        ),
                        const SizedBox(height: 8),
                        const Text('Latest Transactions', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                        const SizedBox(height: 6),
                        ...((_dash!['latest_transactions'] as List?) ?? []).map(
                          (t) => Card(
                            child: ListTile(
                              title: Text(t['merchant'] ?? ''),
                              subtitle: Text('${t['category']} • ${t['transaction_date']}'),
                              trailing: Text(
                                '${t['tx_type'] == 'CREDIT' ? '+' : ''}${formatInr(t['amount'] ?? 0)}',
                                style: TextStyle(
                                  fontWeight: FontWeight.bold,
                                  color: t['tx_type'] == 'CREDIT' ? Colors.greenAccent : Colors.white,
                                ),
                              ),
                            ),
                          ),
                        ),
                      ],
                    );
                  },
                ),
        ),
      ),
    );
  }

  Widget _kpi(String label, String val) => Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(label, style: const TextStyle(color: Colors.white70, fontSize: 14)),
              Text(val, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            ],
          ),
        ),
      );
}
