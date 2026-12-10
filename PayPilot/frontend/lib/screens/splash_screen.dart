import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../services/api_service.dart';
import 'dashboard_screen.dart';
import 'login_screen.dart';

class SplashScreen extends StatefulWidget {
  const SplashScreen({super.key});

  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen> {
  @override
  void initState() {
    super.initState();
    Future.delayed(const Duration(milliseconds: 900), () {
      if (!mounted) return;
      final api = context.read<ApiService>();
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(
          builder: (_) => api.isAuthenticated ? const DashboardScreen() : const LoginScreen(),
        ),
      );
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: const Color(0xFF6C63FF).withOpacity(0.18),
              ),
              child: const Icon(Icons.currency_rupee_rounded, size: 54, color: Color(0xFF00F2FE)),
            ),
            const SizedBox(height: 16),
            const Text('PayPilot', style: TextStyle(fontSize: 28, fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            const Text('AI Personal Finance for India', style: TextStyle(color: Colors.white60)),
          ],
        ),
      ),
    );
  }
}

