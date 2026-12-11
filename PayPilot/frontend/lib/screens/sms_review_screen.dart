import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';

class SmsReviewScreen extends StatefulWidget {
  const SmsReviewScreen({super.key});

  @override
  State<SmsReviewScreen> createState() => _SmsReviewScreenState();
}

class _SmsReviewScreenState extends State<SmsReviewScreen> {
  List<SmsQueueItem> _items = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final list = await context.read<ApiService>().getPendingSms();
      if (mounted) setState(() => _items = list);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openReviewSheet(SmsQueueItem item) async {
    final mCtrl = TextEditingController(text: item.merchant);
    final aCtrl = TextEditingController(text: item.amount?.toString() ?? '');
    final cCtrl = TextEditingController(text: item.category);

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
                if (item.extractionSource == 'ML_MODEL') ...[
                  const Align(
                    alignment: Alignment.centerLeft,
                    child: Chip(
                      label: Text('Read by on-device model', style: TextStyle(fontSize: 11, color: Color(0xFF00F2FE))),
                      backgroundColor: Color(0xFF1E1E2F),
                      visualDensity: VisualDensity.compact,
                    ),
                  ),
                  const SizedBox(height: 6),
                ],
                Text(item.reviewReason ?? 'Please confirm details', style: const TextStyle(color: Colors.amber, fontSize: 13)),
                const SizedBox(height: 6),
                Text(item.rawMessage, style: const TextStyle(color: Colors.white70, fontSize: 13)),
                const SizedBox(height: 12),
                TextField(controller: mCtrl, decoration: const InputDecoration(labelText: 'Merchant', border: OutlineInputBorder())),
                const SizedBox(height: 10),
                TextField(controller: aCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Amount (₹)', border: OutlineInputBorder())),
                const SizedBox(height: 10),
                TextField(controller: cCtrl, decoration: const InputDecoration(labelText: 'Category', border: OutlineInputBorder())),
                const SizedBox(height: 14),
                ElevatedButton(
                  onPressed: () async {
                    final amt = double.tryParse(aCtrl.text) ?? 0;
                    if (amt > 0) {
                      await context.read<ApiService>().confirmSms(item.id, mCtrl.text.trim(), amt, cCtrl.text.trim());
                      if (ctx.mounted) Navigator.pop(ctx);
                      _load();
                    }
                  },
                  style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF6C63FF), foregroundColor: Colors.white),
                  child: const Text('Confirm & Save'),
                ),
                const SizedBox(height: 8),
                OutlinedButton(
                  onPressed: () async {
                    await context.read<ApiService>().rejectSms(item.id);
                    if (ctx.mounted) Navigator.pop(ctx);
                    _load();
                  },
                  child: const Text('Reject', style: TextStyle(color: Colors.redAccent)),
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
      appBar: AppBar(title: const Text('SMS Pending Review'), backgroundColor: Colors.transparent),
      body: SafeArea(
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : _items.isEmpty
                ? const Center(child: Text('No pending SMS messages to review.'))
                : ListView.builder(
                    padding: const EdgeInsets.all(12),
                    itemCount: _items.length,
                    itemBuilder: (_, i) {
                      final item = _items[i];
                      return Card(
                        margin: const EdgeInsets.only(bottom: 10),
                        child: ListTile(
                          onTap: () => _openReviewSheet(item),
                          title: Text('${item.merchant} • ${item.amount != null ? formatInr(item.amount!) : "Amount?"}'),
                          subtitle: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              if (item.extractionSource == 'ML_MODEL')
                                const Padding(
                                  padding: EdgeInsets.only(top: 4, bottom: 2),
                                  child: Text(
                                    'Read by on-device model',
                                    style: TextStyle(color: Color(0xFF00F2FE), fontSize: 11, fontWeight: FontWeight.w600),
                                  ),
                                ),
                              Text(item.reviewReason ?? 'Tap to confirm or reject', style: const TextStyle(color: Colors.amber)),
                            ],
                          ),
                          trailing: const Icon(Icons.chevron_right_rounded),
                        ),
                      );
                    },
                  ),
      ),
    );
  }
}
