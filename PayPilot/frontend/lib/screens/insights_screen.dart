import 'package:flutter/material.dart';
import 'affordability_screen.dart';
import 'friend_ledger_screen.dart';
import 'prediction_screen.dart';
import 'receipt_scanner_screen.dart';
import 'savings_tips_screen.dart';
import 'sms_review_screen.dart';

class InsightsScreen extends StatelessWidget {
  const InsightsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Insights & Tools'), backgroundColor: Colors.transparent),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            _tile(
              context,
              icon: Icons.trending_up_rounded,
              title: 'Overspending Prediction',
              subtitle: '30-day average, month-end forecast & risk level',
              target: const PredictionScreen(),
            ),
            _tile(
              context,
              icon: Icons.savings_rounded,
              title: 'Savings Tips & Health Score',
              subtitle: 'Category savings suggestions & 0–100 score',
              target: const SavingsTipsScreen(),
            ),
            _tile(
              context,
              icon: Icons.shopping_bag_rounded,
              title: 'Can I Afford This?',
              subtitle: 'Check purchases against your safety buffer',
              target: const AffordabilityScreen(),
            ),
            _tile(
              context,
              icon: Icons.people_alt_rounded,
              title: 'Friend Ledger',
              subtitle: 'Track shared money & reconcile bank balance',
              target: const FriendLedgerScreen(),
            ),
            _tile(
              context,
              icon: Icons.sms_rounded,
              title: 'SMS Pending Review',
              subtitle: 'Confirm or reject parsed bank alerts',
              target: const SmsReviewScreen(),
            ),
            _tile(
              context,
              icon: Icons.document_scanner_rounded,
              title: 'Receipt Scanner',
              subtitle: 'Parse bills, GST/CGST/SGST & items',
              target: const ReceiptScannerScreen(),
            ),
          ],
        ),
      ),
    );
  }

  Widget _tile(
    BuildContext context, {
    required IconData icon,
    required String title,
    required String subtitle,
    required Widget target,
  }) {
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: ListTile(
        minLeadingWidth: 40,
        leading: Icon(icon, color: const Color(0xFF00F2FE), size: 28),
        title: Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
        subtitle: Text(subtitle),
        trailing: const Icon(Icons.chevron_right_rounded),
        onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => target)),
      ),
    );
  }
}

