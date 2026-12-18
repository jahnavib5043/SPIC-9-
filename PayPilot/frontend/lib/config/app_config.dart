import 'package:flutter/foundation.dart';

class AppConfig {
  AppConfig._();

  /// Override at build time with:
  ///   flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
  ///   flutter build apk --release --dart-define=API_BASE_URL=https://api.paypilot.example.com
  static const String envApiBaseUrl =
      String.fromEnvironment('API_BASE_URL', defaultValue: '');

  static const String devEmulatorUrl = 'http://10.0.2.2:8000';
  static const String devLanUrl = 'http://192.168.29.62:8000';
  static const String prodHttpsUrl = 'https://api.paypilot.app';

  static String get defaultBaseUrl {
    if (envApiBaseUrl.isNotEmpty) {
      return normalizeUrl(envApiBaseUrl);
    }
    if (kReleaseMode) {
      return prodHttpsUrl;
    }
    return devLanUrl;
  }

  static String normalizeUrl(String raw) {
    final trimmed = raw.trim();
    if (trimmed.endsWith('/')) {
      return trimmed.substring(0, trimmed.length - 1);
    }
    return trimmed;
  }

  /// Enforce HTTPS in release builds unless explicitly overridden via API_BASE_URL.
  static bool isValidForBuild(String url) {
    final uri = Uri.tryParse(url);
    if (uri == null || !uri.hasScheme || uri.host.isEmpty) return false;
    if (kReleaseMode && envApiBaseUrl.isEmpty) {
      return uri.scheme == 'https';
    }
    return uri.scheme == 'http' || uri.scheme == 'https';
  }
}

