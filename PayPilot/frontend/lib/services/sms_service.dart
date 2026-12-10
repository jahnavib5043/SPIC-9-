import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_sms_inbox/flutter_sms_inbox.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'api_service.dart';

class SmsService {
  static const _askedKey = 'sms_permission_asked';
  static const _lastSyncKey = 'sms_last_sync_ms';

  static const Set<String> _knownSenders = {
    'HDFCBK', 'SBIINB', 'SBIUPI', 'SBICRD', 'ICICIB', 'AXISBK', 'KOTAKB',
    'PNBSMS', 'YESBNK', 'PAYTM', 'PYTM', 'INDUSB', 'BOIIND', 'CANBNK',
    'UNIONB', 'IDFCFB', 'FEDBNK', 'BOBSMS', 'RBLBNK', 'AMEXIN', 'GPAY', 'PHONEPE',
  };

  static bool isRecognizedSender(String sender) {
    final raw = sender.trim().toUpperCase();
    if (raw.isEmpty) return false;
    final match = RegExp(r'^(?:[A-Z0-9]{2}-)?([A-Z0-9]{3,12})(?:-([A-Z]))?$').firstMatch(raw);
    if (match == null) return false;
    final header = match.group(1) ?? '';
    final suffix = match.group(2);
    if (suffix == 'P') return false;
    return _knownSenders.contains(header);
  }

  static bool isOtpOrPromo(String msg) {
    final lower = msg.toLowerCase();
    const promos = ['pre-approved', 'apply now', 'exclusive offer', 'win cash', 'click here', 'claim now'];
    if (promos.any((p) => lower.contains(p))) return true;
    if (RegExp(r'\b\d{4,8}\s+is\s+(?:your\s+)?otp\b').hasMatch(lower) ||
        RegExp(r'\botp\s*(?:is|:|-)\s*\d{4,8}\b').hasMatch(lower)) {
      return true;
    }
    final hasTxVerb = RegExp(r'\b(debited|credited|spent|paid|sent|withdrawn|transferred|received)\b').hasMatch(lower);
    if (lower.contains('otp') && !hasTxVerb) return true;
    return false;
  }

  static String redactOnDevice(String msg) {
    var out = msg.replaceAll(RegExp(r'https?://\S+|www\.\S+', caseSensitive: false), '[LINK]');
    out = out.replaceAll(
      RegExp(r'(?:avl\.?\s*bal(?:ance)?|available\s+bal(?:ance)?)\s*(?:is|:)?\s*(?:rs\.?|inr|₹)?\s*[\d,]+(?:\.\d{1,2})?', caseSensitive: false),
      '[BAL_REDACTED]',
    );
    out = out.replaceAll(RegExp(r'\b\d{13,19}\b'), '[NUM_REDACTED]');
    out = out.replaceAll(RegExp(r'(?:\+91[\-\s]?[6-9]\d{9}|(?<!\d)[6-9]\d{9})(?!\d)'), '[PHONE]');
    return out;
  }

  Future<String> getPermissionStatusLabel() async {
    if (!Platform.isAndroid) {
      return 'Not available on iOS (use manual entry or bank linking)';
    }
    final status = await Permission.sms.status;
    if (status.isGranted) return 'Granted (Android)';
    if (status.isPermanentlyDenied) return 'Permanently denied';
    return 'Not granted';
  }

  Future<bool> requestSmsPermissionOnce(BuildContext context) async {
    if (!Platform.isAndroid) return false;
    final prefs = await SharedPreferences.getInstance();
    final current = await Permission.sms.status;
    if (current.isGranted) return true;

    if (current.isPermanentlyDenied) {
      if (context.mounted) {
        await showDialog(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('SMS Permission Disabled'),
            content: const Text(
              'SMS permission was permanently denied. You can enable it in Android Settings or enter transactions manually.',
            ),
            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
              ElevatedButton(
                onPressed: () {
                  openAppSettings();
                  Navigator.pop(ctx);
                },
                child: const Text('Open settings'),
              ),
            ],
          ),
        );
      }
      return false;
    }

    if (prefs.getBool(_askedKey) == true) {
      return false; // Never nag
    }
    await prefs.setBool(_askedKey, true);

    if (!context.mounted) return false;
    final proceed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Allow Bank SMS Reading?'),
        content: const Text(
          'PayPilot only reads bank, card, and UPI alerts—never personal chats or OTPs. '
          'Because Android grants inbox access as all-or-nothing, PayPilot checks the sender ID on your device first, '
          'immediately ignores everything else, and redacts phone numbers, full card numbers, links, and balances before uploading.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Not Now')),
          ElevatedButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Allow')),
        ],
      ),
    );
    if (proceed != true) return false;
    final result = await Permission.sms.request();
    return result.isGranted;
  }

  Future<Map<String, dynamic>> syncNewBankSms(ApiService api) async {
    if (!Platform.isAndroid) {
      return {'error': 'SMS reading is only supported on Android. Use manual entry or bank linking on iOS.'};
    }
    if (!await Permission.sms.isGranted) {
      return {'error': 'SMS permission not granted.'};
    }

    final prefs = await SharedPreferences.getInstance();
    final lastSyncMs = prefs.getInt(_lastSyncKey) ?? 0;

    final query = SmsQuery();
    final messages = await query.querySms(kinds: [SmsQueryKind.inbox]);

    final payload = <Map<String, dynamic>>[];
    int maxSeenMs = lastSyncMs;

    for (final m in messages) {
      final ts = m.date?.millisecondsSinceEpoch ?? 0;
      if (ts <= lastSyncMs) continue;
      if (ts > maxSeenMs) maxSeenMs = ts;

      final sender = m.address ?? '';
      final body = m.body ?? '';
      if (!isRecognizedSender(sender)) continue;
      if (isOtpOrPromo(body)) continue;

      payload.add({
        'sender_id': sender,
        'message': redactOnDevice(body),
        'received_at': m.date?.toIso8601String(),
      });
    }

    if (payload.isEmpty) {
      await prefs.setInt(_lastSyncKey, maxSeenMs);
      return {'summary': {'saved': 0, 'pending_review': 0, 'skipped': 0, 'duplicate_skipped': 0}};
    }

    final res = await api.syncSmsBatch(payload);
    await prefs.setInt(_lastSyncKey, maxSeenMs);
    return res;
  }
}

