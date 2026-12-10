import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../services/api_service.dart';

class PredictionScreen extends StatefulWidget {
  const PredictionScreen({super.key});

  @override
  State<PredictionScreen> createState() => _PredictionScreenState();
}

class _PredictionScreenState extends State<PredictionScreen> {
  Map<String, dynamic>? _data;

  @override
  void initState() {
    super.initState();
    context.read<ApiService>().getPrediction().then((v) {
      if (mounted) setState(() => _data = v);
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Overspending Prediction'), backgroundColor: Colors.transparent),
      body: _data == null
          ? const Center(child: CircularProgressIndicator())
          : Padding(
              padding: const EdgeInsets.all(16),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(18),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Risk Level: ${_data!['risk_level']}', style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
                      const SizedBox(height: 12),
                      Text('30-Day Daily Avg: ${formatInr(_data!['daily_average'] ?? 0)}'),
                      Text('Projected Month-End: ${formatInr(_data!['projected_month_end'] ?? 0)}'),
                      Text('Projected Weekly: ${formatInr(_data!['projected_weekly'] ?? 0)}'),
                      const SizedBox(height: 12),
                      Text(_data!['warning_message'] ?? '', style: const TextStyle(color: Colors.white70)),
                    ],
                  ),
                ),
              ),
            ),
    );
  }
}

