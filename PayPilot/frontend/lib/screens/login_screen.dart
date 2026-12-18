import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:local_auth/local_auth.dart';
import 'package:provider/provider.dart';
import '../services/api_service.dart';
import 'dashboard_screen.dart';
import 'register_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _emailCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  final _serverCtrl = TextEditingController();
  final LocalAuthentication _auth = LocalAuthentication();
  bool _rememberMe = true;
  bool _hasSavedBio = false;
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final api = context.read<ApiService>();
    _serverCtrl.text = api.baseUrl;
    _loadSaved();
  }

  Future<void> _loadSaved() async {
    final api = context.read<ApiService>();
    final savedEmail = await api.getSavedEmail();
    final creds = await api.getSavedCredentials();
    bool canBio = false;
    try {
      canBio = await _auth.canCheckBiometrics || await _auth.isDeviceSupported();
    } catch (_) {}
    if (!mounted) return;
    setState(() {
      if (savedEmail != null && _emailCtrl.text.isEmpty) {
        _emailCtrl.text = savedEmail;
      }
      _hasSavedBio = creds != null && canBio;
    });
  }

  Future<void> _biometricSignIn() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final api = context.read<ApiService>();
      final creds = await api.getSavedCredentials();
      if (creds == null) throw Exception('No saved login details found');
      final ok = await _auth.authenticate(
        localizedReason: 'Sign in to PayPilot with your fingerprint',
        options: const AuthenticationOptions(stickyAuth: true, biometricOnly: false),
      );
      if (!ok) {
        if (mounted) setState(() => _loading = false);
        return;
      }
      if (!kReleaseMode && _serverCtrl.text.trim().isNotEmpty) {
        await api.setCustomBaseUrl(_serverCtrl.text.trim());
      }
      await api.login(creds['email']!, creds['password']!, rememberMe: true);
      if (!mounted) return;
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => const DashboardScreen()));
    } catch (e) {
      if (mounted) setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _submit() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final api = context.read<ApiService>();
      if (!kReleaseMode && _serverCtrl.text.trim().isNotEmpty) {
        await api.setCustomBaseUrl(_serverCtrl.text.trim());
      }
      await api.login(_emailCtrl.text.trim(), _passCtrl.text, rememberMe: _rememberMe);
      if (!mounted) return;
      Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => const DashboardScreen()));
    } catch (e) {
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('PayPilot', style: TextStyle(fontSize: 28, fontWeight: FontWeight.bold, color: Color(0xFFF3D078))),
                const SizedBox(height: 6),
                const Text('AI Personal Finance for India (₹)', style: TextStyle(color: Color(0xFF9CC2B8))),
                const SizedBox(height: 24),
                TextField(
                  controller: _emailCtrl,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(labelText: 'Email', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 14),
                TextField(
                  controller: _passCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(labelText: 'Password', border: OutlineInputBorder()),
                ),
                if (!kReleaseMode) ...[
                  const SizedBox(height: 14),
                  TextField(
                    controller: _serverCtrl,
                    keyboardType: TextInputType.url,
                    decoration: const InputDecoration(
                      labelText: 'Server address (dev only)',
                      hintText: 'http://10.0.2.2:8000 or http://<LAN-IP>:8000',
                      border: OutlineInputBorder(),
                    ),
                  ),
                ],
                const SizedBox(height: 8),
                CheckboxListTile(
                  value: _rememberMe,
                  onChanged: (v) => setState(() => _rememberMe = v ?? true),
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: const Text('Save login & enable fingerprint unlock', style: TextStyle(fontSize: 13)),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: const TextStyle(color: Colors.redAccent)),
                ],
                const SizedBox(height: 20),
                ElevatedButton(
                  onPressed: _loading ? null : _submit,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFFD4AF37),
                    foregroundColor: const Color(0xFF0B1020),
                    padding: const EdgeInsets.symmetric(vertical: 14),
                  ),
                  child: _loading ? const CircularProgressIndicator() : const Text('Sign In'),
                ),
                if (_hasSavedBio) ...[
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    onPressed: _loading ? null : _biometricSignIn,
                    icon: const Icon(Icons.fingerprint_rounded, color: Color(0xFF34D399)),
                    label: const Text('Sign in with Fingerprint'),
                  ),
                ],
                TextButton(
                  onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const RegisterScreen())),
                  child: const Text('New to PayPilot? Create account'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

