import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import 'ai_assistant_screen.dart';
import 'insights_screen.dart';
import 'profile_screen.dart';
import 'sms_review_screen.dart';
import 'transactions_screen.dart';

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  int _idx = 0;

  @override
  Widget build(BuildContext context) {
    final pages = [
      const _HomeTab(),
      const TransactionsScreen(),
      const AiAssistantScreen(),
      const InsightsScreen(),
      const ProfileScreen(),
    ];
    return Scaffold(
      body: pages[_idx],
      bottomNavigationBar: NavigationBar(
        backgroundColor: const Color(0xFF27293D),
        selectedIndex: _idx,
        onDestinationSelected: (i) => setState(() => _idx = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.dashboard_rounded), label: 'Dashboard'),
          NavigationDestination(icon: Icon(Icons.receipt_long_rounded), label: 'Transactions'),
          NavigationDestination(icon: Icon(Icons.auto_awesome_rounded), label: 'Assistant'),
          NavigationDestination(icon: Icon(Icons.insights_rounded), label: 'Insights'),
          NavigationDestination(icon: Icon(Icons.person_rounded), label: 'Profile'),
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
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final data = await context.read<ApiService>().getDashboard();
      if (mounted) setState(() => _dash = data);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final screenW = MediaQuery.of(context).size.width;
    return Scaffold(
      appBar: AppBar(
        title: const Text('PayPilot'),
        backgroundColor: Colors.transparent,
        actions: [
          IconButton(
            icon: const Icon(Icons.sms_rounded),
            tooltip: 'SMS Review',
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const SmsReviewScreen())),
          ),
        ],
      ),
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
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
