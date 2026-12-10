import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';

class FriendLedgerScreen extends StatefulWidget {
  const FriendLedgerScreen({super.key});

  @override
  State<FriendLedgerScreen> createState() => _FriendLedgerScreenState();
}

class _FriendLedgerScreenState extends State<FriendLedgerScreen> {
  Map<String, dynamic>? _summary;
  List<TransactionModel> _txs = [];
  final Set<int> _selectedIds = {};
  String _bulkOwner = 'MINE';
  int? _bulkPersonId;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final api = context.read<ApiService>();
      final s = await api.getLedgerSummary();
      final t = await api.getTransactions();
      if (mounted) {
        setState(() {
          _summary = s;
          _txs = t;
          _selectedIds.clear();
          final people = (s['people'] as List?) ?? [];
          if (_bulkPersonId == null && people.isNotEmpty) {
            _bulkPersonId = people[0]['id'] as int;
          }
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _showAddPersonSheet() async {
    final nameCtrl = TextEditingController();
    final balCtrl = TextEditingController();
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF27293D),
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text('Add Friend to Ledger', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
              const SizedBox(height: 12),
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Friend Name', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: balCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Starting Amount (₹)', border: OutlineInputBorder())),
              const SizedBox(height: 14),
              ElevatedButton(
                onPressed: () async {
                  if (nameCtrl.text.trim().isNotEmpty) {
                    await context.read<ApiService>().addLedgerPerson(
                          nameCtrl.text.trim(),
                          double.tryParse(balCtrl.text) ?? 0.0,
                        );
                    if (ctx.mounted) Navigator.pop(ctx);
                    _load();
                  }
                },
                style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF6C63FF), foregroundColor: Colors.white),
                child: const Text('Save Person'),
              ),
            ],
          ),
        ),
      ),
    );
  }

  String _ownerLabel(TransactionModel t, Map<int, String> personMap) {
    if (t.ownerType == null) return 'Unassigned';
    if (t.ownerType == 'MINE') return 'Mine';
    if (t.ownerType == 'SHARED') return 'Shared';
    return personMap[t.ledgerPersonId] ?? 'Friend';
  }

  @override
  Widget build(BuildContext context) {
    final people = (_summary?['people'] as List?) ?? [];
    final Map<int, String> personMap = {
      for (final p in people) p['id'] as int: (p['name'] ?? '').toString(),
    };
    final int? firstPersonId = people.isNotEmpty ? people[0]['id'] as int : null;
    final bool reconciled = _summary?['reconciled'] == true;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Friend Ledger'),
        backgroundColor: Colors.transparent,
        actions: [
          IconButton(icon: const Icon(Icons.person_add_alt_1_rounded), onPressed: _showAddPersonSheet),
        ],
      ),
      body: SafeArea(
        child: _loading || _summary == null
            ? const Center(child: CircularProgressIndicator())
            : RefreshIndicator(
                onRefresh: _load,
                child: ListView(
                  padding: const EdgeInsets.all(14),
                  children: [
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              mainAxisAlignment: MainAxisAlignment.spaceBetween,
                              children: [
                                Text('Bank: ${formatInr(_summary!['bank_balance'] ?? 0)}', style: const TextStyle(fontWeight: FontWeight.bold)),
                                Chip(
                                  label: Text(reconciled ? 'Reconciled' : 'Unassigned: ${_summary!['unassigned_count']}'),
                                  backgroundColor: reconciled ? Colors.green.withOpacity(0.2) : Colors.red.withOpacity(0.2),
                                ),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Text("Friends' Money: ${formatInr(_summary!['total_people_balance'] ?? 0)}", style: const TextStyle(color: Colors.amber)),
                            Text('My Own Money: ${formatInr(_summary!['user_own_money'] ?? 0)}', style: const TextStyle(color: Colors.greenAccent)),
                            Text('Difference: ${formatInr(_summary!['difference'] ?? 0)}'),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 8),
                    ...people.map((p) => Card(
                          child: ListTile(
                            title: Text(p['name'] ?? ''),
                            subtitle: Text(
                              p['overdraft_warning'] != null
                                  ? '⚠ ${p['overdraft_warning']}'
                                  : 'Opening: ${formatInr(p['opening_balance'] ?? 0)}',
                              style: TextStyle(color: p['overdraft_warning'] != null ? Colors.redAccent : Colors.white70),
                            ),
                            trailing: Text(formatInr(p['balance'] ?? 0), style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                          ),
                        )),
                    if (_selectedIds.isNotEmpty)
                      Card(
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Row(
                                children: [
                                  Expanded(
                                    child: DropdownButtonFormField<String>(
                                      value: _bulkOwner,
                                      decoration: const InputDecoration(isDense: true, border: OutlineInputBorder()),
                                      items: const [
                                        DropdownMenuItem(value: 'MINE', child: Text('Mine')),
                                        DropdownMenuItem(value: 'PERSON', child: Text('Friend')),
                                        DropdownMenuItem(value: 'SHARED', child: Text('Shared 50/50')),
                                      ],
                                      onChanged: (v) => setState(() => _bulkOwner = v ?? 'MINE'),
                                    ),
                                  ),
                                  if (_bulkOwner != 'MINE' && people.isNotEmpty) ...[
                                    const SizedBox(width: 8),
                                    Expanded(
                                      child: DropdownButtonFormField<int>(
                                        value: _bulkPersonId ?? firstPersonId,
                                        decoration: const InputDecoration(isDense: true, border: OutlineInputBorder()),
                                        items: people
                                            .map((p) => DropdownMenuItem<int>(
                                                  value: p['id'] as int,
                                                  child: Text(p['name'] ?? ''),
                                                ))
                                            .toList(),
                                        onChanged: (v) => setState(() => _bulkPersonId = v),
                                      ),
                                    ),
                                  ],
                                ],
                              ),
                              const SizedBox(height: 8),
                              ElevatedButton(
                                onPressed: () async {
                                  await context.read<ApiService>().bulkTagLedger(
                                        _selectedIds.toList(),
                                        _bulkOwner,
                                        personId: _bulkOwner == 'MINE' ? null : (_bulkPersonId ?? firstPersonId),
                                      );
                                  _load();
                                },
                                style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF6C63FF), foregroundColor: Colors.white),
                                child: Text('Bulk Tag Selected (${_selectedIds.length})'),
                              ),
                            ],
                          ),
                        ),
                      ),
                    const SizedBox(height: 8),
                    const Text('Ledger Rules & Bulk Tagging', style: TextStyle(fontWeight: FontWeight.w600)),
                    const SizedBox(height: 6),
                    ..._txs.take(30).map((t) {
                      final isCredit = t.txType.toUpperCase() == 'CREDIT';
                      final amtColor = isCredit ? Colors.greenAccent : Colors.redAccent;
                      final amtPrefix = isCredit ? '+' : '-';
                      final amtTag = isCredit ? 'Received' : 'Sent';
                      final currentVal = t.ownerType == null
                          ? null
                          : (t.ownerType == 'MINE' ? 'MINE|' : '${t.ownerType}|${t.ledgerPersonId ?? ""}');
                      final rulePersonId = t.ledgerPersonId ?? firstPersonId;

                      final dropdownItems = <DropdownMenuItem<String>>[
                        const DropdownMenuItem(value: 'MINE|', child: Text('Mine')),
                        ...people.map((p) => DropdownMenuItem(
                              value: 'PERSON|${p['id']}',
                              child: Text(p['name'] ?? ''),
                            )),
                        ...people.map((p) => DropdownMenuItem(
                              value: 'SHARED|${p['id']}',
                              child: Text(people.length > 1 ? 'Shared 50/50 (${p['name']})' : 'Shared 50/50'),
                            )),
                      ];

                      return Card(
                        margin: const EdgeInsets.only(bottom: 8),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Checkbox(
                                    value: _selectedIds.contains(t.id),
                                    onChanged: (v) => setState(() => v == true ? _selectedIds.add(t.id) : _selectedIds.remove(t.id)),
                                  ),
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(t.merchant, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15)),
                                        Text(t.transactionDate, style: const TextStyle(fontSize: 12, color: Colors.white60)),
                                      ],
                                    ),
                                  ),
                                  Column(
                                    crossAxisAlignment: CrossAxisAlignment.end,
                                    children: [
                                      Text('$amtPrefix${formatInr(t.amount)} ($amtTag)', style: TextStyle(fontWeight: FontWeight.bold, color: amtColor)),
                                      Text(_ownerLabel(t, personMap), style: const TextStyle(fontSize: 12, color: Color(0xFF00F2FE))),
                                    ],
                                  ),
                                ],
                              ),
                              const SizedBox(height: 6),
                              Row(
                                children: [
                                  Expanded(
                                    child: DropdownButtonFormField<String>(
                                      value: dropdownItems.any((d) => d.value == currentVal) ? currentVal : null,
                                      hint: const Text('Select owner...'),
                                      decoration: const InputDecoration(isDense: true, border: OutlineInputBorder(), contentPadding: EdgeInsets.symmetric(horizontal: 10, vertical: 10)),
                                      items: dropdownItems,
                                      onChanged: (val) async {
                                        if (val == null) return;
                                        final parts = val.split('|');
                                        final oType = parts[0];
                                        final pId = parts.length > 1 && parts[1].isNotEmpty ? int.tryParse(parts[1]) : null;
                                        final res = await context.read<ApiService>().updateTransactionOwner(
                                              t.id,
                                              oType,
                                              personId: pId,
                                              splitPercent: 50,
                                            );
                                        if (res['warning'] != null && mounted) {
                                          ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(res['warning'])));
                                        }
                                        _load();
                                      },
                                    ),
                                  ),
                                  if (rulePersonId != null) ...[
                                    const SizedBox(width: 8),
                                    ElevatedButton(
                                      onPressed: () async {
                                        await context.read<ApiService>().createLedgerRule(rulePersonId, t.merchant);
                                        if (mounted) {
                                          ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Rule created & applied')));
                                        }
                                        _load();
                                      },
                                      style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF6C63FF), foregroundColor: Colors.white),
                                      child: const Text('Rule'),
                                    ),
                                  ],
                                ],
                              ),
                            ],
                          ),
                        ),
                      );
                    }),
                    const SizedBox(height: 12),
                    const Text(
                      'This is an estimate based on your tagging, not an official bank statement.',
                      style: TextStyle(fontSize: 13, color: Colors.white60),
                      textAlign: TextAlign.center,
                    ),
                  ],
                ),
              ),
      ),
    );
  }
}
