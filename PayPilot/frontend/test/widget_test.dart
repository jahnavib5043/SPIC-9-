import 'package:flutter_test/flutter_test.dart';
import 'package:paypilot/config/app_config.dart';
import 'package:paypilot/services/api_service.dart';

void main() {
  test('AppConfig normalizes URLs and validates schemes', () {
    expect(AppConfig.normalizeUrl('http://10.0.2.2:8000/'), 'http://10.0.2.2:8000');
    expect(AppConfig.isValidForBuild('http://10.0.2.2:8000'), isTrue);
    expect(AppConfig.isValidForBuild('https://api.paypilot.app'), isTrue);
    expect(AppConfig.isValidForBuild('not-a-url'), isFalse);
  });

  test('ApiService exposes initial sync status label', () {
    final api = ApiService();
    expect(api.syncStatus, SyncStatus.syncedJustNow);
    expect(api.syncStatusLabel, 'Synced just now');
  });
}
