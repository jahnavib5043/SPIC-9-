import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';

class SavingsTipsScreen extends StatefulWidget {
  const SavingsTipsScreen({super.key});

  @override
  State<SavingsTipsScreen> createState() => _SavingsTipsScreenState();
}

class _SavingsTipsScreenState extends State<SavingsTipsScreen> {
  Map<String, dynamic>? _data;

  @override
  void initState() {
    super.initState();
    context.read<ApiService>().getSavingsTips().then((v) {
      if (mounted) setState(() => _data = v);
    });
  }

  @override
  Widget build(BuildContext context) {
    final tips = (_data?['tips'] as List?) ?? [];
    return Scaffold(
      appBar: AppBar(title: const Text('Savings Tips'), backgroundColor: Colors.transparent),
      body: _data == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Card(
                  child: ListTile(
                    title: Text('Health Score: ${_data!['health_score']}/100'),
                    subtitle: Text('Potential Savings: ${formatInr(_data!['total_potential_saving'] ?? 0)}'),
                  ),
                ),
                const SizedBox(height: 8),
                ...tips.map((t) => Card(
                      child: ListTile(
                        leading: const Icon(Icons.lightbulb_outline, color: Color(0xFF00F2FE)),
                        title: Text(t['category'] ?? ''),
                        subtitle: Text(t['tip'] ?? ''),
                        trailing: Text(formatInr(t['estimated_saving'] ?? 0)),
                      ),
                    )),
              ],
            ),
    );
  }
}

