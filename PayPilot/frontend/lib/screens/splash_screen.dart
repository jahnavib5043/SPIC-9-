import 'package:flutter/material.dart';
import 'package:local_auth/local_auth.dart';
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
  final LocalAuthentication _auth = LocalAuthentication();
  bool _needsUnlock = false;

  @override
  void initState() {
    super.initState();
    _boot();
  }

  Future<void> _boot() async {
    final api = context.read<ApiService>();
    await Future.wait([
      api.sessionReady,
      Future.delayed(const Duration(milliseconds: 650)),
    ]);
    if (!mounted) return;
    if (!api.isAuthenticated) {
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => const LoginScreen()));
      return;
    }
    await _unlockWithBiometrics();
  }

  Future<void> _unlockWithBiometrics() async {
    bool canBio = false;
    try {
      canBio = await _auth.canCheckBiometrics || await _auth.isDeviceSupported();
    } catch (_) {
      canBio = false;
    }

    if (!canBio) {
      if (!mounted) return;
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => const DashboardScreen()));
      return;
    }

    bool ok = false;
    try {
      ok = await _auth.authenticate(
        localizedReason: 'Unlock PayPilot with your fingerprint',
        options: const AuthenticationOptions(stickyAuth: true, biometricOnly: false),
      );
    } catch (_) {
      ok = true; // Fallback gracefully on devices without enrolled credentials
    }

    if (!mounted) return;
    if (ok) {
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => const DashboardScreen()));
    } else {
      setState(() => _needsUnlock = true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: const Color(0xFFD4AF37).withOpacity(0.16),
                ),
                child: const Icon(Icons.currency_rupee_rounded, size: 54, color: Color(0xFFF3D078)),
              ),
              const SizedBox(height: 16),
              const Text(
                'PayPilot',
                style: TextStyle(fontSize: 28, fontWeight: FontWeight.bold, color: Color(0xFFF3D078)),
              ),
              const SizedBox(height: 6),
              const Text('AI Personal Finance for India', style: TextStyle(color: Color(0xFF9CC2B8))),
              if (_needsUnlock) ...[
                const SizedBox(height: 28),
                ElevatedButton.icon(
                  onPressed: _unlockWithBiometrics,
                  icon: const Icon(Icons.fingerprint_rounded),
                  label: const Text('Unlock with Fingerprint'),
                ),
                const SizedBox(height: 8),
                TextButton(
                  onPressed: () => Navigator.pushReplacement(
                    context,
                    MaterialPageRoute(builder: (_) => const LoginScreen()),
                  ),
                  child: const Text('Use Email & Password'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
