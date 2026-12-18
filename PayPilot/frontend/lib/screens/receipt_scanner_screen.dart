import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:provider/provider.dart';
import '../services/api_service.dart';

class ReceiptScannerScreen extends StatefulWidget {
  const ReceiptScannerScreen({super.key});

  @override
  State<ReceiptScannerScreen> createState() => _ReceiptScannerScreenState();
}

class _ReceiptScannerScreenState extends State<ReceiptScannerScreen> {
  final _ocrCtrl = TextEditingController();
  final _shopCtrl = TextEditingController();
  final _dateCtrl = TextEditingController();
  final _totalCtrl = TextEditingController();
  final _catCtrl = TextEditingController();
  final _payCtrl = TextEditingController(text: 'UPI');

  final ImagePicker _picker = ImagePicker();
  Uint8List? _imageBytes;
  Map<String, dynamic>? _parsed;
  List<Map<String, dynamic>> _items = [];
  List<Map<String, dynamic>> _taxes = [];
  bool _showRaw = false;
  bool _loading = false;

  void _applyParsed(Map<String, dynamic> data) {
    setState(() {
      _parsed = data;
      if ((data['raw_text'] ?? '').toString().isNotEmpty) {
        _ocrCtrl.text = data['raw_text'].toString();
      }
      _shopCtrl.text = data['merchant'] ?? data['shop_name'] ?? '';
      _dateCtrl.text = data['date'] ?? data['bill_date'] ?? '';
      _totalCtrl.text = (data['grand_total'] ?? data['total_amount'] ?? 0).toString();
      _catCtrl.text = data['category'] ?? data['suggested_category'] ?? 'Other';
      _payCtrl.text = data['payment_method'] ?? 'UPI';
      _items = List<Map<String, dynamic>>.from(data['items'] ?? []);
      _taxes = List<Map<String, dynamic>>.from(data['taxes'] ?? []);
    });
  }

  Future<void> _pickAndScan(ImageSource source) async {
    try {
      final picked = await _picker.pickImage(source: source, imageQuality: 85, maxWidth: 1800);
      if (picked == null) return;
      final bytes = await picked.readAsBytes();
      if (!mounted) return;
      setState(() {
        _imageBytes = bytes;
        _loading = true;
      });
      final data = await context.read<ApiService>().scanReceiptImage(bytes, picked.name);
      if (!mounted) return;
      _applyParsed(data);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
        );
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _parse() async {
    if (_ocrCtrl.text.trim().isEmpty) return;
    setState(() => _loading = true);
    try {
      final data = await context.read<ApiService>().parseReceiptText(_ocrCtrl.text);
      if (!mounted) return;
      _applyParsed(data);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  double get _totalTaxSum => _taxes.fold(0.0, (s, t) => s + ((t['amount'] as num?)?.toDouble() ?? 0.0));

  Widget _checkChip(String key) {
    final conf = (_parsed?['confidence'] as Map?)?[key];
    final low = (conf is num && conf < 0.75) || (key == 'grand_total' && _parsed?['needs_review'] == true);
    if (!low) return const SizedBox.shrink();
    return Container(
      margin: const EdgeInsets.only(left: 8),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(color: Colors.redAccent.withOpacity(0.2), borderRadius: BorderRadius.circular(12)),
      child: const Text('check this', style: TextStyle(color: Colors.redAccent, fontSize: 11, fontWeight: FontWeight.w600)),
    );
  }

  Future<void> _save() async {
    final total = double.tryParse(_totalCtrl.text) ?? 0;
    if (_shopCtrl.text.trim().isEmpty || total <= 0) return;

    final corrections = <Map<String, dynamic>>[];
    if (_parsed != null) {
      if ((_parsed!['merchant'] ?? '') != _shopCtrl.text.trim()) {
        corrections.add({'field_name': 'merchant', 'original_value': _parsed!['merchant'], 'corrected_value': _shopCtrl.text.trim()});
      }
      if (((_parsed!['grand_total'] ?? 0) as num).toDouble() != total) {
        corrections.add({'field_name': 'grand_total', 'original_value': _parsed!['grand_total'], 'corrected_value': total});
      }
    }

    await context.read<ApiService>().saveReceipt({
      'shop_name': _shopCtrl.text.trim(),
      'total_amount': total,
      'tax_amount': _totalTaxSum,
      'bill_date': _dateCtrl.text.trim().isEmpty ? null : _dateCtrl.text.trim(),
      'items': _items,
      'taxes': _taxes,
      'category': _catCtrl.text.trim(),
      'payment_method': _payCtrl.text.trim(),
      'corrections': corrections,
    });
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Receipt saved as transaction')));
      setState(() => _parsed = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final reasons = (_parsed?['review_reasons'] as List?) ?? [];
    return Scaffold(
      appBar: AppBar(title: const Text('Receipt Scanner'), backgroundColor: Colors.transparent),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Row(
              children: [
                Expanded(
                  child: ElevatedButton.icon(
                    onPressed: _loading ? null : () => _pickAndScan(ImageSource.camera),
                    icon: const Icon(Icons.camera_alt_rounded),
                    label: const Text('Open Camera'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _loading ? null : () => _pickAndScan(ImageSource.gallery),
                    icon: const Icon(Icons.photo_library_rounded),
                    label: const Text('Upload Photo'),
                  ),
                ),
              ],
            ),
            if (_imageBytes != null) ...[
              const SizedBox(height: 12),
              ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: Image.memory(_imageBytes!, height: 180, fit: BoxFit.cover),
              ),
            ],
            const SizedBox(height: 12),
            TextField(
              controller: _ocrCtrl,
              maxLines: 5,
              decoration: const InputDecoration(labelText: 'Or Paste Receipt OCR Text', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: ElevatedButton(
                    onPressed: _loading ? null : _parse,
                    child: _loading ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Parse Receipt'),
                  ),
                ),
                const SizedBox(width: 8),
                OutlinedButton(onPressed: _loading ? null : _parse, child: const Text('Re-scan')),
              ],
            ),
            if (_parsed != null) ...[
              const SizedBox(height: 16),
              if (reasons.isNotEmpty)
                Card(
                  color: Colors.redAccent.withOpacity(0.15),
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Text(reasons.join(' • '), style: const TextStyle(color: Colors.redAccent, fontSize: 12)),
                  ),
                ),
              Row(children: [const Text('Merchant'), _checkChip('merchant')]),
              const SizedBox(height: 4),
              TextField(controller: _shopCtrl, decoration: const InputDecoration(border: OutlineInputBorder())),
              const SizedBox(height: 10),
              Row(children: [const Text('Grand Total (₹)'), _checkChip('grand_total')]),
              const SizedBox(height: 4),
              TextField(controller: _totalCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: _dateCtrl, decoration: const InputDecoration(labelText: 'Date (YYYY-MM-DD)', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: _catCtrl, decoration: const InputDecoration(labelText: 'Category', border: OutlineInputBorder())),
              const SizedBox(height: 12),
              Text('Items detected: ${_items.length}', style: const TextStyle(fontWeight: FontWeight.bold)),
              ..._items.asMap().entries.map((e) => ListTile(
                    dense: true,
                    title: Text(e.value['name']?.toString() ?? ''),
                    trailing: Text('₹${e.value['amount'] ?? 0}'),
                  )),
              const SizedBox(height: 8),
              Text('Taxes (Total Tax: ₹${_totalTaxSum.toStringAsFixed(2)})', style: const TextStyle(fontWeight: FontWeight.bold)),
              ..._taxes.map((t) => ListTile(
                    dense: true,
                    title: Text('${t['type']} ${t['rate'] != null ? "@${t['rate']}%" : ""}'),
                    trailing: Text('₹${t['amount']}'),
                  )),
              const SizedBox(height: 10),
              TextButton(
                onPressed: () => setState(() => _showRaw = !_showRaw),
                child: Text(_showRaw ? 'Hide raw OCR text' : 'Show raw OCR text'),
              ),
              if (_showRaw)
                Container(
                  padding: const EdgeInsets.all(10),
                  color: Colors.black26,
                  child: Text(_parsed!['raw_text'] ?? '', style: const TextStyle(fontSize: 12)),
                ),
              const SizedBox(height: 12),
              ElevatedButton(
                onPressed: _save,
                style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF00F2FE), foregroundColor: Colors.black),
                child: const Text('Approve & Save Expense'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

