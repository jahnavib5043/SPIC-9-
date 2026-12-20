import 'dart:async';
import 'dart:convert';
import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import '../config/app_config.dart';
import '../models/models.dart';
import 'local_cache_service.dart';

enum SyncStatus { syncedJustNow, syncing, offlinePending }

class ApiService extends ChangeNotifier with WidgetsBindingObserver {
  final FlutterSecureStorage _secureStorage = const FlutterSecureStorage();
  final LocalCacheService _cache = LocalCacheService();
  final Uuid _uuid = const Uuid();

  String _baseUrl = AppConfig.defaultBaseUrl;
  String? _token;
  String? _userName;
  String? _userEmail;

  SyncStatus _syncStatus = SyncStatus.syncedJustNow;
  int _syncGeneration = 0;
  int _pendingOps = 0;
  final List<Map<String, dynamic>> _conflicts = [];

  WebSocketChannel? _wsChannel;
  StreamSubscription? _wsSub;
  StreamSubscription? _connSub;
  Timer? _reconnectTimer;
  Timer? _fallbackTimer;
  int _backoffSeconds = 1;
  bool _wsConnected = false;
  bool _syncInFlight = false;
  bool _lifecycleBound = false;
  final Completer<void> _sessionCompleter = Completer<void>();

  Future<void> get sessionReady => _sessionCompleter.future;

  String get baseUrl => _baseUrl;
  bool get isAuthenticated => _token != null && _token!.isNotEmpty;
  String? get userName => _userName;
  String? get userEmail => _userEmail;
  SyncStatus get syncStatus => _syncStatus;
  int get syncGeneration => _syncGeneration;
  List<Map<String, dynamic>> get conflicts => List.unmodifiable(_conflicts);

  String get syncStatusLabel {
    switch (_syncStatus) {
      case SyncStatus.syncing:
        return 'Syncing...';
      case SyncStatus.offlinePending:
        return 'Offline - changes will sync';
      case SyncStatus.syncedJustNow:
        return _pendingOps > 0 ? 'Offline - changes will sync' : 'Synced just now';
    }
  }

  void clearConflicts() {
    _conflicts.clear();
    notifyListeners();
  }

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (_token != null) 'Authorization': 'Bearer $_token',
      };

  Future<void> setCustomBaseUrl(String rawUrl) async {
    if (kReleaseMode) return;
    final normalized = AppConfig.normalizeUrl(rawUrl);
    if (!AppConfig.isValidForBuild(normalized)) {
      throw Exception('Invalid server address');
    }
    _baseUrl = normalized;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('paypilot_server_url', normalized);
    notifyListeners();
    if (isAuthenticated) {
      _reconnectWebSocketNow();
    }
  }

  Future<void> loadSession() async {
    if (!_lifecycleBound) {
      WidgetsBinding.instance.addObserver(this);
      _lifecycleBound = true;
      _connSub = Connectivity().onConnectivityChanged.listen((results) {
        final hasNet = results.any((r) => r != ConnectivityResult.none);
        if (hasNet && isAuthenticated) {
          syncNow();
        }
      });
    }

    if (!kReleaseMode) {
      final prefs = await SharedPreferences.getInstance();
      final savedUrl = prefs.getString('paypilot_server_url');
      if (savedUrl != null && savedUrl.isNotEmpty && AppConfig.isValidForBuild(savedUrl)) {
        _baseUrl = savedUrl;
      }
    }

    _token = await _secureStorage.read(key: 'paypilot_token');
    _userName = await _secureStorage.read(key: 'paypilot_name');
    _userEmail = await _secureStorage.read(key: 'paypilot_email');
    _pendingOps = await _cache.pendingCount();
    if (_pendingOps > 0) {
      _syncStatus = SyncStatus.offlinePending;
    }
    notifyListeners();

    if (isAuthenticated) {
      _startRealtime();
      unawaited(syncNow());
    }
    if (!_sessionCompleter.isCompleted) {
      _sessionCompleter.complete();
    }
  }

  Future<void> saveCredentials(String email, String password) async {
    await _secureStorage.write(key: 'paypilot_saved_email', value: email);
    await _secureStorage.write(key: 'paypilot_saved_password', value: password);
  }

  Future<void> clearSavedCredentials() async {
    await _secureStorage.delete(key: 'paypilot_saved_email');
    await _secureStorage.delete(key: 'paypilot_saved_password');
  }

  Future<Map<String, String>?> getSavedCredentials() async {
    final email = await _secureStorage.read(key: 'paypilot_saved_email');
    final password = await _secureStorage.read(key: 'paypilot_saved_password');
    if (email != null && email.isNotEmpty && password != null && password.isNotEmpty) {
      return {'email': email, 'password': password};
    }
    return null;
  }

  Future<String?> getSavedEmail() => _secureStorage.read(key: 'paypilot_saved_email');

  @override
  void dispose() {
    _stopRealtime();
    _connSub?.cancel();
    if (_lifecycleBound) {
      WidgetsBinding.instance.removeObserver(this);
      _lifecycleBound = false;
    }
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && isAuthenticated) {
      syncNow();
    }
  }

  Future<void> _saveSession(String token, String name, String email) async {
    await _secureStorage.write(key: 'paypilot_token', value: token);
    await _secureStorage.write(key: 'paypilot_name', value: name);
    await _secureStorage.write(key: 'paypilot_email', value: email);
    _token = token;
    _userName = name;
    _userEmail = email;
    notifyListeners();
    _startRealtime();
    await syncNow();
  }

  Future<void> logout() async {
    _stopRealtime();
    await _secureStorage.delete(key: 'paypilot_token');
    await _secureStorage.delete(key: 'paypilot_name');
    await _secureStorage.delete(key: 'paypilot_email');
    await _cache.clearAll();
    _token = null;
    _userName = null;
    _userEmail = null;
    _pendingOps = 0;
    _conflicts.clear();
    _syncStatus = SyncStatus.syncedJustNow;
    notifyListeners();
  }

  void _startRealtime() {
    _stopRealtime();
    _connectWebSocket();
    _fallbackTimer = Timer.periodic(const Duration(seconds: 30), (_) {
      if (!_wsConnected && isAuthenticated) {
        syncNow();
      }
    });
  }

  void _stopRealtime() {
    _reconnectTimer?.cancel();
    _reconnectTimer = null;
    _fallbackTimer?.cancel();
    _fallbackTimer = null;
    _wsSub?.cancel();
    _wsSub = null;
    try {
      _wsChannel?.sink.close();
    } catch (_) {}
    _wsChannel = null;
    _wsConnected = false;
  }

  void _reconnectWebSocketNow() {
    _wsSub?.cancel();
    try {
      _wsChannel?.sink.close();
    } catch (_) {}
    _wsConnected = false;
    _backoffSeconds = 1;
    _connectWebSocket();
  }

  void _connectWebSocket() {
    if (!isAuthenticated) return;
    final httpUri = Uri.parse(_baseUrl);
    final wsScheme = httpUri.scheme == 'https' ? 'wss' : 'ws';
    final wsUri = httpUri.replace(
      scheme: wsScheme,
      path: '/ws/events',
      queryParameters: {'token': _token!},
    );
    try {
      _wsChannel = WebSocketChannel.connect(wsUri);
      _wsConnected = true;
      _backoffSeconds = 1;
      _wsSub = _wsChannel!.stream.listen(
        (message) {
          _wsConnected = true;
          _backoffSeconds = 1;
          try {
            final decoded = jsonDecode(message.toString());
            if (decoded is Map && decoded['entity'] != null) {
              unawaited(syncNow());
            }
          } catch (_) {}
        },
        onError: (_) => _scheduleReconnect(),
        onDone: () => _scheduleReconnect(),
      );
    } catch (_) {
      _scheduleReconnect();
    }
  }

  void _scheduleReconnect() {
    _wsConnected = false;
    if (!isAuthenticated) return;
    _reconnectTimer?.cancel();
    _reconnectTimer = Timer(Duration(seconds: _backoffSeconds), _connectWebSocket);
    _backoffSeconds = (_backoffSeconds * 2).clamp(1, 30);
  }

  Future<void> syncNow() async {
    if (!isAuthenticated || _syncInFlight) return;
    _syncInFlight = true;
    _syncStatus = SyncStatus.syncing;
    notifyListeners();

    try {
      await _flushOfflineQueue();
      int? cursor = await _cache.getCursor();
      bool hasMore = true;
      int page = 1;
      while (hasMore) {
        final params = <String, String>{'page': '$page', 'page_size': '200'};
        if (cursor != null) params['cursor'] = '$cursor';
        final uri = Uri.parse('$_baseUrl/api/sync/changes').replace(queryParameters: params);
        final res = await http.get(uri, headers: _headers).timeout(const Duration(seconds: 10));
        if (res.statusCode == 401) {
          await logout();
          return;
        }
        if (res.statusCode != 200) throw Exception('Sync failed (${res.statusCode})');
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        final changes = (data['changes'] as List?) ?? [];
        for (final item in changes) {
          if (item is! Map) continue;
          final entity = item['entity']?.toString() ?? '';
          final action = item['action']?.toString() ?? 'upsert';
          final record = Map<String, dynamic>.from((item['record'] as Map?) ?? {});
          if (action == 'delete' || record['deleted_at'] != null) {
            final id = (item['id'] ?? record['id']) as num?;
            if (id != null) await _cache.markDeleted(entity, id.toInt());
          } else if (entity == 'profile') {
            await _cache.setKv('profile', record);
          } else {
            await _cache.upsertEntity(entity, record);
          }
        }
        final newCursor = (data['cursor'] as num?)?.toInt();
        if (newCursor != null) {
          cursor = newCursor;
          await _cache.setCursor(newCursor);
        }
        hasMore = data['has_more'] == true && changes.isNotEmpty;
        page++;
      }

      _pendingOps = await _cache.pendingCount();
      _syncStatus = _pendingOps > 0 ? SyncStatus.offlinePending : SyncStatus.syncedJustNow;
      _syncGeneration++;
    } catch (_) {
      _pendingOps = await _cache.pendingCount();
      _syncStatus = SyncStatus.offlinePending;
    } finally {
      _syncInFlight = false;
      notifyListeners();
    }
  }

  Future<void> _flushOfflineQueue() async {
    final ops = await _cache.getPendingOperations();
    if (ops.isEmpty) return;

    final batch = ops.map((op) {
      return {
        'entity': op['entity'],
        'action': op['action'],
        'id': op['record_id'],
        'client_uuid': op['client_uuid'],
        'idempotency_key': op['idempotency_key'],
        'base_updated_at': op['base_updated_at'],
        'client_updated_at': op['client_updated_at'],
        'data': jsonDecode(op['payload'] as String),
      };
    }).toList();

    final cursor = await _cache.getCursor();
    final res = await http
        .post(
          Uri.parse('$_baseUrl/api/sync/push'),
          headers: _headers,
          body: jsonEncode({'operations': batch, 'cursor': cursor}),
        )
        .timeout(const Duration(seconds: 12));

    if (res.statusCode != 200) throw Exception('Queue flush failed');
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    final newConflicts = (data['conflicts'] as List?) ?? [];
    for (final c in newConflicts) {
      if (c is Map) _conflicts.add(Map<String, dynamic>.from(c));
    }
    for (final op in ops) {
      await _cache.deleteQueuedOperation((op['id'] as num).toInt());
    }
    _pendingOps = await _cache.pendingCount();
  }

  Future<void> login(String email, String password, {bool rememberMe = true}) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'password': password}),
    );
    final data = jsonDecode(res.body);
    if (res.statusCode != 200) {
      throw Exception(data['detail'] ?? 'Login failed');
    }
    if (rememberMe) {
      await saveCredentials(email, password);
    } else {
      await clearSavedCredentials();
    }
    await _saveSession(data['access_token'], data['name'], data['email']);
  }

  Future<void> register(String name, String email, String phone, String password) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/register'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'name': name, 'email': email, 'phone': phone, 'password': password}),
    );
    final data = jsonDecode(res.body);
    if (res.statusCode != 201 && res.statusCode != 200) {
      throw Exception(data['detail'] ?? 'Registration failed');
    }
    await _saveSession(data['access_token'], data['name'], data['email']);
  }

  Future<Map<String, dynamic>> getDashboard() async {
    try {
      final res = await http.get(Uri.parse('$_baseUrl/dashboard'), headers: _headers).timeout(const Duration(seconds: 8));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        await _cache.setKv('dashboard', data);
        return data;
      }
    } catch (_) {}
    final cached = await _cache.getKv('dashboard');
    if (cached is Map) return Map<String, dynamic>.from(cached);
    return {
      'this_month_spending': 0,
      'monthly_budget': 0,
      'remaining_balance': 0,
      'financial_health_score': 0,
      'profile_incomplete': false,
      'category_distribution': [],
      'six_month_trend': [],
      'latest_transactions': [],
    };
  }

  Future<List<TransactionModel>> getTransactions({String? merchant, String? category}) async {
    try {
      final params = <String, String>{};
      if (merchant != null && merchant.isNotEmpty) params['merchant'] = merchant;
      if (category != null && category.isNotEmpty) params['category'] = category;
      final uri = Uri.parse('$_baseUrl/transactions').replace(queryParameters: params.isEmpty ? null : params);
      final res = await http.get(uri, headers: _headers).timeout(const Duration(seconds: 8));
      if (res.statusCode == 200) {
        final list = jsonDecode(res.body) as List;
        if (params.isEmpty) await _cache.replaceEntities('transaction', list);
        return list.map((e) => TransactionModel.fromJson(e)).toList();
      }
    } catch (_) {}

    var cached = await _cache.getEntities('transaction');
    if (merchant != null && merchant.isNotEmpty) {
      final m = merchant.toLowerCase();
      cached = cached.where((t) => (t['merchant']?.toString() ?? '').toLowerCase().contains(m)).toList();
    }
    if (category != null && category.isNotEmpty) {
      cached = cached.where((t) => t['category'] == category).toList();
    }
    return cached.map((e) => TransactionModel.fromJson(e)).toList();
  }

  Future<void> addTransaction({
    required double amount,
    required String merchant,
    String? category,
    String paymentMethod = 'UPI',
    String txType = 'DEBIT',
  }) async {
    final clientUuid = _uuid.v4();
    final payload = {
      'amount': amount,
      'merchant': merchant,
      'category': category,
      'payment_method': paymentMethod,
      'tx_type': txType,
      'client_uuid': clientUuid,
    };
    try {
      final res = await http
          .post(
            Uri.parse('$_baseUrl/transactions'),
            headers: {..._headers, 'Idempotency-Key': clientUuid},
            body: jsonEncode(payload),
          )
          .timeout(const Duration(seconds: 8));
      if (res.statusCode == 201 || res.statusCode == 200) {
        final created = jsonDecode(res.body) as Map<String, dynamic>;
        await _cache.upsertEntity('transaction', created);
        _syncGeneration++;
        notifyListeners();
        return;
      }
    } catch (_) {}

    // Offline fallback: queue and cache optimistically
    final tempId = -DateTime.now().millisecondsSinceEpoch;
    await _cache.upsertEntity('transaction', {
      ...payload,
      'id': tempId,
      'category': category ?? 'Other',
      'transaction_date': DateTime.now().toIso8601String().substring(0, 10),
    });
    await _cache.enqueueOperation(
      clientUuid: clientUuid,
      idempotencyKey: clientUuid,
      entity: 'transaction',
      action: 'create',
      payload: payload,
    );
    _pendingOps = await _cache.pendingCount();
    _syncStatus = SyncStatus.offlinePending;
    _syncGeneration++;
    notifyListeners();
  }

  Future<void> updateTransaction({
    required int id,
    required double amount,
    required String merchant,
    String? category,
    String? paymentMethod,
    String? txType,
    String? baseUpdatedAt,
  }) async {
    final body = <String, dynamic>{
      'amount': amount,
      'merchant': merchant,
    };
    if (category != null) body['category'] = category;
    if (paymentMethod != null) body['payment_method'] = paymentMethod;
    if (txType != null) body['tx_type'] = txType;
    if (baseUpdatedAt != null) body['base_updated_at'] = baseUpdatedAt;
    body['client_updated_at'] = DateTime.now().toUtc().toIso8601String();

    try {
      final res = await http
          .put(
            Uri.parse('$_baseUrl/transactions/$id'),
            headers: _headers,
            body: jsonEncode(body),
          )
          .timeout(const Duration(seconds: 8));
      if (res.statusCode == 200) {
        final updated = jsonDecode(res.body) as Map<String, dynamic>;
        if (updated['conflict'] is Map) {
          _conflicts.add(Map<String, dynamic>.from(updated['conflict'] as Map));
        }
        await _cache.upsertEntity('transaction', updated);
        _syncGeneration++;
        notifyListeners();
        return;
      }
    } catch (_) {}

    await _cache.enqueueOperation(
      clientUuid: _uuid.v4(),
      idempotencyKey: _uuid.v4(),
      entity: 'transaction',
      action: 'update',
      recordId: id,
      payload: body,
      baseUpdatedAt: baseUpdatedAt,
    );
    _pendingOps = await _cache.pendingCount();
    _syncStatus = SyncStatus.offlinePending;
    notifyListeners();
  }

  Future<void> deleteTransaction(int id) async {
    try {
      final res = await http
          .delete(Uri.parse('$_baseUrl/transactions/$id'), headers: _headers)
          .timeout(const Duration(seconds: 8));
      if (res.statusCode == 200) {
        await _cache.markDeleted('transaction', id);
        _syncGeneration++;
        notifyListeners();
        return;
      }
    } catch (_) {}

    await _cache.markDeleted('transaction', id);
    await _cache.enqueueOperation(
      clientUuid: _uuid.v4(),
      idempotencyKey: _uuid.v4(),
      entity: 'transaction',
      action: 'delete',
      recordId: id,
      payload: {'id': id},
    );
    _pendingOps = await _cache.pendingCount();
    _syncStatus = SyncStatus.offlinePending;
    _syncGeneration++;
    notifyListeners();
  }

  Future<Map<String, dynamic>> getPrediction() async {
    try {
      final res = await http.get(Uri.parse('$_baseUrl/prediction'), headers: _headers).timeout(const Duration(seconds: 8));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        await _cache.setKv('prediction', data);
        return data;
      }
    } catch (_) {}
    final cached = await _cache.getKv('prediction');
    if (cached is Map) return Map<String, dynamic>.from(cached);
    return {'daily_average': 0, 'projected_month_end': 0, 'risk_level': 'Low'};
  }

  Future<Map<String, dynamic>> getSavingsTips() async {
    try {
      final res = await http.get(Uri.parse('$_baseUrl/savings-tips'), headers: _headers).timeout(const Duration(seconds: 8));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        await _cache.setKv('savings_tips', data);
        return data;
      }
    } catch (_) {}
    final cached = await _cache.getKv('savings_tips');
    if (cached is Map) return Map<String, dynamic>.from(cached);
    return {'tips': []};
  }

  Future<Map<String, dynamic>> sendChat(String message) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/chat'),
      headers: _headers,
      body: jsonEncode({'message': message}),
    );
    return jsonDecode(res.body);
  }

  Future<List<dynamic>> getChatHistory() async {
    final res = await http.get(Uri.parse('$_baseUrl/chat/history'), headers: _headers);
    return jsonDecode(res.body) as List;
  }

  Future<Map<String, dynamic>> getFinanceProfile() async {
    try {
      final res = await http.get(Uri.parse('$_baseUrl/api/profile/finance'), headers: _headers).timeout(const Duration(seconds: 8));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        await _cache.setKv('profile', data);
        return data;
      }
    } catch (_) {}
    final cached = await _cache.getKv('profile');
    if (cached is Map) return Map<String, dynamic>.from(cached);
    return {};
  }

  Future<void> updateFinanceProfile(Map<String, dynamic> data) async {
    await http.put(
      Uri.parse('$_baseUrl/api/profile/finance'),
      headers: _headers,
      body: jsonEncode(data),
    );
  }

  Future<Map<String, dynamic>> syncSmsBatch(List<Map<String, dynamic>> messages) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/api/sms/sync-batch'),
      headers: _headers,
      body: jsonEncode({'messages': messages}),
    );
    return jsonDecode(res.body);
  }

  Future<List<SmsQueueItem>> getPendingSms() async {
    try {
      final res = await http.get(Uri.parse('$_baseUrl/api/sms/pending'), headers: _headers).timeout(const Duration(seconds: 8));
      if (res.statusCode == 200) {
        final list = jsonDecode(res.body) as List;
        await _cache.replaceEntities('sms_queue', list);
        return list.map((e) => SmsQueueItem.fromJson(e)).toList();
      }
    } catch (_) {}
    final cached = await _cache.getEntities('sms_queue');
    return cached.map((e) => SmsQueueItem.fromJson(e)).toList();
  }

  Future<void> confirmSms(int id, String merchant, double amount, String category) async {
    await http.post(
      Uri.parse('$_baseUrl/api/sms/confirm/$id'),
      headers: _headers,
      body: jsonEncode({'merchant': merchant, 'amount': amount, 'category': category}),
    );
  }

  Future<void> rejectSms(int id) async {
    await http.post(Uri.parse('$_baseUrl/api/sms/reject/$id'), headers: _headers);
  }

  Future<Map<String, dynamic>> checkAffordability(String query) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/api/affordability/check'),
      headers: _headers,
      body: jsonEncode({'query': query}),
    );
    return jsonDecode(res.body);
  }

  Future<void> createSavingsGoal(String itemName, double targetAmount, int months) async {
    await http.post(
      Uri.parse('$_baseUrl/api/affordability/goals'),
      headers: _headers,
      body: jsonEncode({
        'item_name': itemName,
        'target_amount': targetAmount,
        'target_months': months < 1 ? 1 : months,
      }),
    );
  }

  Future<void> remindAffordabilityLater(String itemName, double price) async {
    await http.post(
      Uri.parse('$_baseUrl/api/affordability/remind'),
      headers: _headers,
      body: jsonEncode({'item_name': itemName, 'price': price, 'days_from_now': 7}),
    );
  }

  Future<Map<String, dynamic>> getLedgerSummary() async {
    try {
      final res = await http.get(Uri.parse('$_baseUrl/api/ledger/summary'), headers: _headers).timeout(const Duration(seconds: 8));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        await _cache.setKv('ledger_summary', data);
        return data;
      }
    } catch (_) {}
    final cached = await _cache.getKv('ledger_summary');
    if (cached is Map) return Map<String, dynamic>.from(cached);
    return {'people': [], 'unassigned_count': 0};
  }

  Future<void> addLedgerPerson(String name, double openingBalance) async {
    await http.post(
      Uri.parse('$_baseUrl/api/ledger/people'),
      headers: _headers,
      body: jsonEncode({'name': name, 'opening_balance': openingBalance}),
    );
  }

  Future<Map<String, dynamic>> updateTransactionOwner(
    int txId,
    String ownerType, {
    int? personId,
    double splitPercent = 50.0,
  }) async {
    final res = await http.put(
      Uri.parse('$_baseUrl/api/transactions/$txId/owner'),
      headers: _headers,
      body: jsonEncode({
        'owner_type': ownerType,
        'ledger_person_id': personId,
        'split_percent': splitPercent,
      }),
    );
    return jsonDecode(res.body);
  }

  Future<void> bulkTagLedger(List<int> ids, String ownerType, {int? personId}) async {
    await http.post(
      Uri.parse('$_baseUrl/api/ledger/bulk-tag'),
      headers: _headers,
      body: jsonEncode({
        'transaction_ids': ids,
        'owner_type': ownerType,
        'ledger_person_id': personId,
        'split_percent': 50.0,
      }),
    );
  }

  Future<void> createLedgerRule(int personId, String merchant) async {
    await http.post(
      Uri.parse('$_baseUrl/api/ledger/rules'),
      headers: _headers,
      body: jsonEncode({
        'ledger_person_id': personId,
        'match_type': 'MERCHANT',
        'match_value': merchant,
        'owner_type': 'PERSON',
        'apply_to_existing': true,
      }),
    );
  }

  Future<Map<String, dynamic>> parseReceiptText(String ocrText, {bool useAi = false}) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/api/receipts/parse'),
      headers: _headers,
      body: jsonEncode({'ocr_text': ocrText, 'use_ai': useAi}),
    );
    return jsonDecode(res.body);
  }

  Future<Map<String, dynamic>> scanReceiptImage(
    Uint8List bytes,
    String filename, {
    bool useAi = false,
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$_baseUrl/api/receipts/scan-image'));
    if (_token != null) req.headers['Authorization'] = 'Bearer $_token';
    req.fields['use_ai'] = useAi ? 'true' : 'false';
    final lower = filename.toLowerCase();
    final subtype = lower.endsWith('.png')
        ? 'png'
        : lower.endsWith('.webp')
            ? 'webp'
            : 'jpeg';
    req.files.add(
      http.MultipartFile.fromBytes(
        'file',
        bytes,
        filename: filename,
        contentType: MediaType('image', subtype),
      ),
    );
    final streamed = await req.send().timeout(const Duration(seconds: 30));
    final body = await streamed.stream.bytesToString();
    final decoded = jsonDecode(body) as Map<String, dynamic>;
    if (streamed.statusCode != 200) {
      throw Exception(decoded['detail'] ?? 'Receipt scan failed');
    }
    return decoded;
  }

  Future<void> saveReceipt(Map<String, dynamic> payload) async {
    await http.post(
      Uri.parse('$_baseUrl/api/receipts/save'),
      headers: _headers,
      body: jsonEncode(payload),
    );
  }

  // --- Safety Center ---
  Future<Map<String, dynamic>> getSafetySummary() async {
    final res = await http.get(Uri.parse('$_baseUrl/api/safety/summary'), headers: _headers);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getSafetyRiskHistory({int days = 90}) async {
    final res = await http.get(Uri.parse('$_baseUrl/api/safety/risk/history?days=$days'), headers: _headers);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getEmergencyPlan() async {
    final res = await http.get(Uri.parse('$_baseUrl/api/safety/emergency-plan'), headers: _headers);
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> toggleEmergencyMode(bool enabled) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/api/safety/emergency-mode'),
      headers: _headers,
      body: jsonEncode({'enabled': enabled}),
    );
    notifyListeners();
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateSafetySettings({int? targetMonths}) async {
    final res = await http.put(
      Uri.parse('$_baseUrl/api/safety/settings'),
      headers: _headers,
      body: jsonEncode({'if_target': null, if (targetMonths != null) 'target_months': targetMonths}),
    );
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> contributeEmergencyPot(double amount) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/api/safety/pot/contribute'),
      headers: _headers,
      body: jsonEncode({'amount': amount}),
    );
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> withdrawEmergencyPot(double amount, String reason) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/api/safety/pot/withdraw'),
      headers: _headers,
      body: jsonEncode({'amount': amount, 'reason': reason, 'confirmed': true}),
    );
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    if (res.statusCode != 200) {
      throw Exception(data['detail'] ?? 'Withdrawal failed');
    }
    return data;
  }

  Future<Map<String, dynamic>> calculateNeedCash(double amount, int deadlineDays) async {
    final res = await http.post(
      Uri.parse('$_baseUrl/api/safety/need-cash'),
      headers: _headers,
      body: jsonEncode({'amount': amount, 'deadline_days': deadlineDays}),
    );
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<void> markSafetyAlertRead(int id) async {
    await http.post(Uri.parse('$_baseUrl/api/safety/alerts/$id/read'), headers: _headers);
  }
}
