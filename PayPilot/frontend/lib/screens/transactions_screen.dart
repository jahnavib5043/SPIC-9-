import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';

class TransactionsScreen extends StatefulWidget {
  const TransactionsScreen({super.key});

  @override
  State<TransactionsScreen> createState() => _TransactionsScreenState();
}

class _TransactionsScreenState extends State<TransactionsScreen> {
  List<TransactionModel> _items = [];
  bool _loading = true;
  final _searchCtrl = TextEditingController();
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
    _searchCtrl.dispose();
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
      final list = await context.read<ApiService>().getTransactions(merchant: _searchCtrl.text.trim());
      if (mounted) setState(() => _items = list);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openTxSheet({TransactionModel? existing}) async {
    final mCtrl = TextEditingController(text: existing?.merchant ?? '');
    final aCtrl = TextEditingController(text: existing != null ? existing.amount.toString() : '');
    String txType = existing?.txType ?? 'DEBIT';

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF27293D),
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(existing == null ? 'Add Transaction' : 'Edit Transaction', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                const SizedBox(height: 12),
                TextField(controller: mCtrl, decoration: const InputDecoration(labelText: 'Merchant', border: OutlineInputBorder())),
                const SizedBox(height: 10),
                TextField(controller: aCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Amount (₹)', border: OutlineInputBorder())),
                const SizedBox(height: 10),
                DropdownButtonFormField<String>(
                  value: txType,
                  decoration: const InputDecoration(border: OutlineInputBorder(), labelText: 'Type'),
                  items: const [
                    DropdownMenuItem(value: 'DEBIT', child: Text('DEBIT (Expense)')),
                    DropdownMenuItem(value: 'CREDIT', child: Text('CREDIT (Income)')),
                  ],
                  onChanged: (v) => txType = v ?? 'DEBIT',
                ),
                const SizedBox(height: 16),
                ElevatedButton(
                  onPressed: () async {
                    final amt = double.tryParse(aCtrl.text) ?? 0;
                    if (amt > 0 && mCtrl.text.trim().isNotEmpty) {
                      final api = context.read<ApiService>();
                      if (existing == null) {
                        await api.addTransaction(amount: amt, merchant: mCtrl.text.trim(), txType: txType);
                      } else {
                        await api.updateTransaction(id: existing.id, amount: amt, merchant: mCtrl.text.trim(), txType: txType);
                      }
                      if (ctx.mounted) Navigator.pop(ctx);
                      _load();
                    }
                  },
                  style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF6C63FF), foregroundColor: Colors.white),
                  child: const Text('Save Transaction'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Transactions'), backgroundColor: Colors.transparent),
      floatingActionButton: FloatingActionButton(
        backgroundColor: const Color(0xFF6C63FF),
        onPressed: () => _openTxSheet(),
        child: const Icon(Icons.add),
      ),
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.all(12),
              child: TextField(
                controller: _searchCtrl,
                onChanged: (_) => _load(),
                decoration: const InputDecoration(
                  hintText: 'Search merchant...',
                  prefixIcon: Icon(Icons.search),
                  border: OutlineInputBorder(),
                ),
              ),
            ),
            Expanded(
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : ListView.builder(
                      itemCount: _items.length,
                      itemBuilder: (_, i) {
                        final t = _items[i];
                        return Card(
                          margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
                          child: ListTile(
                            onTap: () => _openTxSheet(existing: t),
                            title: Text(t.merchant),
                            subtitle: Text('${t.category} • ${t.paymentMethod} • ${t.transactionDate}'),
                            trailing: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Text(
                                  '${t.txType == 'CREDIT' ? '+' : ''}${formatInr(t.amount)}',
                                  style: TextStyle(
                                    fontWeight: FontWeight.bold,
                                    color: t.txType == 'CREDIT' ? Colors.greenAccent : Colors.white,
                                  ),
                                ),
                                IconButton(
                                  icon: const Icon(Icons.delete_outline, color: Colors.redAccent),
                                  onPressed: () async {
                                    await context.read<ApiService>().deleteTransaction(t.id);
                                    _load();
                                  },
                                ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
    );
  }
}
