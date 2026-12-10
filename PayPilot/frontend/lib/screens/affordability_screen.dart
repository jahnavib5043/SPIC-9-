import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';

class AffordabilityScreen extends StatefulWidget {
  const AffordabilityScreen({super.key});

  @override
  State<AffordabilityScreen> createState() => _AffordabilityScreenState();
}

class _AffordabilityScreenState extends State<AffordabilityScreen> {
  final _queryCtrl = TextEditingController();
  Map<String, dynamic>? _res;
  bool _loading = false;

  Future<void> _check() async {
    if (_queryCtrl.text.trim().isEmpty) return;
    setState(() => _loading = true);
    try {
      final data = await context.read<ApiService>().checkAffordability(_queryCtrl.text.trim());
      if (mounted) setState(() => _res = data);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Color _verdictColor(String verdict) {
    if (verdict == 'YES_NOW') return Colors.greenAccent;
    if (verdict == 'SAVE_FIRST') return Colors.amber;
    return Colors.redAccent;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Can I Afford This?'), backgroundColor: Colors.transparent),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(
            controller: _queryCtrl,
            decoration: const InputDecoration(
              hintText: 'e.g. I want to buy a ₹40,000 phone in 3 months',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 12),
          ElevatedButton(
            onPressed: _loading ? null : _check,
            style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF6C63FF), foregroundColor: Colors.white),
            child: _loading ? const CircularProgressIndicator() : const Text('Check Affordability'),
          ),
          if (_res != null) ...[
            const SizedBox(height: 16),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${_res!['verdict']} — ${_res!['item_name']}',
                      style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: _verdictColor(_res!['verdict'] ?? '')),
                    ),
                    const SizedBox(height: 8),
                    if (_res!['price'] != null) Text('Price: ${formatInr(_res!['price'])}'),
                    if (_res!['numbers'] != null && (_res!['numbers'] as Map).isNotEmpty) ...[
                      Text('Safe Buffer (2 mo): ${formatInr(_res!['numbers']['safe_buffer'] ?? 0)}'),
                      Text('Spendable Now: ${formatInr(_res!['numbers']['spendable_now'] ?? 0)}'),
                      Text('Monthly Free Money: ${formatInr(_res!['numbers']['free_money_per_month'] ?? 0)}'),
                    ],
                    const SizedBox(height: 10),
                    Text(_res!['explanation'] ?? ''),
                    if (_res!['price'] != null) ...[
                      const SizedBox(height: 12),
                      Wrap(
                        spacing: 8,
                        children: [
                          ElevatedButton(
                            onPressed: () async {
                              await context.read<ApiService>().createSavingsGoal(
                                    _res!['item_name'],
                                    (_res!['price'] as num).toDouble(),
                                    _res!['numbers']?['months_needed'] ?? 1,
                                  );
                              if (context.mounted) {
                                ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Savings goal created')));
                              }
                            },
                            child: const Text('Create savings goal'),
                          ),
                          OutlinedButton(
                            onPressed: () async {
                              await context.read<ApiService>().remindAffordabilityLater(
                                    _res!['item_name'],
                                    (_res!['price'] as num).toDouble(),
                                  );
                              if (context.mounted) {
                                ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Reminder set for 7 days')));
                              }
                            },
                            child: const Text('Remind me later'),
                          ),
                        ],
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

