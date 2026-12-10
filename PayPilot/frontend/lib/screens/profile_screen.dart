import 'dart:io';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../services/api_service.dart';
import '../services/sms_service.dart';
import 'login_screen.dart';
import 'sms_review_screen.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  final _incomeCtrl = TextEditingController();
  final _fixedCtrl = TextEditingController();
  final _savingsCtrl = TextEditingController();
  final _budgetCtrl = TextEditingController();
  final _smsService = SmsService();
  String _smsStatus = 'Checking...';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final p = await context.read<ApiService>().getFinanceProfile();
    final smsLabel = await _smsService.getPermissionStatusLabel();
    if (!mounted) return;
    _incomeCtrl.text = p['monthly_income']?.toString() ?? '';
    _fixedCtrl.text = p['fixed_expenses']?.toString() ?? '';
    _savingsCtrl.text = p['emergency_fund']?.toString() ?? '';
    _budgetCtrl.text = p['monthly_budget']?.toString() ?? '';
    setState(() => _smsStatus = smsLabel);
  }

  Future<void> _save() async {
    await context.read<ApiService>().updateFinanceProfile({
      'monthly_income': double.tryParse(_incomeCtrl.text),
      'fixed_expenses': double.tryParse(_fixedCtrl.text),
      'emergency_fund': double.tryParse(_savingsCtrl.text),
      'monthly_budget': double.tryParse(_budgetCtrl.text),
    });
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Profile updated')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = context.watch<ApiService>();
    return Scaffold(
      appBar: AppBar(title: const Text('Financial Profile'), backgroundColor: Colors.transparent),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: ListTile(
              title: Text(api.userName ?? 'PayPilot User'),
              subtitle: Text(api.userEmail ?? ''),
              trailing: TextButton(
                onPressed: () async {
                  await api.logout();
                  if (context.mounted) {
                    Navigator.pushAndRemoveUntil(context, MaterialPageRoute(builder: (_) => const LoginScreen()), (_) => false);
                  }
                },
                child: const Text('Logout', style: TextStyle(color: Colors.redAccent)),
              ),
            ),
          ),
          const SizedBox(height: 12),
          TextField(controller: _incomeCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Monthly Income (₹)', border: OutlineInputBorder())),
          const SizedBox(height: 10),
          TextField(controller: _fixedCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Fixed Expenses (₹)', border: OutlineInputBorder())),
          const SizedBox(height: 10),
          TextField(controller: _savingsCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Emergency Fund / Savings (₹)', border: OutlineInputBorder())),
          const SizedBox(height: 10),
          TextField(controller: _budgetCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Monthly Budget (₹)', border: OutlineInputBorder())),
          const SizedBox(height: 14),
          ElevatedButton(
            onPressed: _save,
            style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF6C63FF), foregroundColor: Colors.white),
            child: const Text('Save Financial Profile'),
          ),
          const SizedBox(height: 20),
          Card(
            child: ListTile(
              leading: const Icon(Icons.sms_outlined, color: Color(0xFF00F2FE)),
              title: const Text('SMS Reader Status'),
              subtitle: Text(_smsStatus),
              trailing: Platform.isAndroid
                  ? ElevatedButton(
                      onPressed: () async {
                        final ok = await _smsService.requestSmsPermissionOnce(context);
                        if (ok && context.mounted) {
                          await _smsService.syncNewBankSms(context.read<ApiService>());
                        }
                        _load();
                      },
                      child: const Text('Sync SMS'),
                    )
                  : null,
            ),
          ),
          TextButton(
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const SmsReviewScreen())),
            child: const Text('Open SMS Pending Review'),
          ),
        ],
      ),
    );
  }
}

