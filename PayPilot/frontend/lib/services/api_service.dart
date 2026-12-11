import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import '../models/models.dart';

class ApiService extends ChangeNotifier {
  static const String baseUrl = 'http://192.168.56.1';

  String? _token;
  String? _userName;
  String? _userEmail;

  bool get isAuthenticated => _token != null && _token!.isNotEmpty;
  String? get userName => _userName;
  String? get userEmail => _userEmail;

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (_token != null) 'Authorization': 'Bearer $_token',
      };

  Future<void> loadSession() async {
    final prefs = await SharedPreferences.getInstance();
    _token = prefs.getString('paypilot_token');
    _userName = prefs.getString('paypilot_name');
    _userEmail = prefs.getString('paypilot_email');
    notifyListeners();
  }

  Future<void> _saveSession(String token, String name, String email) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('paypilot_token', token);
    await prefs.setString('paypilot_name', name);
    await prefs.setString('paypilot_email', email);
    _token = token;
    _userName = name;
    _userEmail = email;
    notifyListeners();
  }

  Future<void> logout() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('paypilot_token');
    _token = null;
    _userName = null;
    _userEmail = null;
    notifyListeners();
  }

  Future<void> login(String email, String password) async {
    final res = await http.post(
      Uri.parse('$baseUrl/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'password': password}),
    );
    final data = jsonDecode(res.body);
    if (res.statusCode != 200) {
      throw Exception(data['detail'] ?? 'Login failed');
    }
    await _saveSession(data['access_token'], data['name'], data['email']);
  }

  Future<void> register(String name, String email, String phone, String password) async {
    final res = await http.post(
      Uri.parse('$baseUrl/register'),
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
    final res = await http.get(Uri.parse('$baseUrl/dashboard'), headers: _headers);
    return jsonDecode(res.body);
  }

  Future<List<TransactionModel>> getTransactions({String? merchant, String? category}) async {
    final params = <String, String>{};
    if (merchant != null && merchant.isNotEmpty) params['merchant'] = merchant;
    if (category != null && category.isNotEmpty) params['category'] = category;
    final uri = Uri.parse('$baseUrl/transactions').replace(queryParameters: params.isEmpty ? null : params);
    final res = await http.get(uri, headers: _headers);
    final list = jsonDecode(res.body) as List;
    return list.map((e) => TransactionModel.fromJson(e)).toList();
  }

  Future<void> addTransaction({
    required double amount,
    required String merchant,
    String? category,
    String paymentMethod = 'UPI',
    String txType = 'DEBIT',
  }) async {
    await http.post(
      Uri.parse('$baseUrl/transactions'),
      headers: _headers,
      body: jsonEncode({
        'amount': amount,
        'merchant': merchant,
        'category': category,
        'payment_method': paymentMethod,
        'tx_type': txType,
      }),
    );
  }

  Future<void> updateTransaction({
    required int id,
    required double amount,
    required String merchant,
    String? category,
    String? paymentMethod,
    String? txType,
  }) async {
    final body = <String, dynamic>{
      'amount': amount,
      'merchant': merchant,
    };
    if (category != null) body['category'] = category;
    if (paymentMethod != null) body['payment_method'] = paymentMethod;
    if (txType != null) body['tx_type'] = txType;
    await http.put(
      Uri.parse('$baseUrl/transactions/$id'),
      headers: _headers,
      body: jsonEncode(body),
    );
  }

  Future<void> deleteTransaction(int id) async {
    await http.delete(Uri.parse('$baseUrl/transactions/$id'), headers: _headers);
  }

  Future<Map<String, dynamic>> getPrediction() async {
    final res = await http.get(Uri.parse('$baseUrl/prediction'), headers: _headers);
    return jsonDecode(res.body);
  }

  Future<Map<String, dynamic>> getSavingsTips() async {
    final res = await http.get(Uri.parse('$baseUrl/savings-tips'), headers: _headers);
    return jsonDecode(res.body);
  }

  Future<Map<String, dynamic>> sendChat(String message) async {
    final res = await http.post(
      Uri.parse('$baseUrl/chat'),
      headers: _headers,
      body: jsonEncode({'message': message}),
    );
    return jsonDecode(res.body);
  }

  Future<List<dynamic>> getChatHistory() async {
    final res = await http.get(Uri.parse('$baseUrl/chat/history'), headers: _headers);
    return jsonDecode(res.body) as List;
  }

  Future<Map<String, dynamic>> getFinanceProfile() async {
    final res = await http.get(Uri.parse('$baseUrl/api/profile/finance'), headers: _headers);
    return jsonDecode(res.body);
  }

  Future<void> updateFinanceProfile(Map<String, dynamic> data) async {
    await http.put(
      Uri.parse('$baseUrl/api/profile/finance'),
      headers: _headers,
      body: jsonEncode(data),
    );
  }

  Future<Map<String, dynamic>> syncSmsBatch(List<Map<String, dynamic>> messages) async {
    final res = await http.post(
      Uri.parse('$baseUrl/api/sms/sync-batch'),
      headers: _headers,
      body: jsonEncode({'messages': messages}),
    );
    return jsonDecode(res.body);
  }

  Future<List<SmsQueueItem>> getPendingSms() async {
    final res = await http.get(Uri.parse('$baseUrl/api/sms/pending'), headers: _headers);
    final list = jsonDecode(res.body) as List;
    return list.map((e) => SmsQueueItem.fromJson(e)).toList();
  }

  Future<void> confirmSms(int id, String merchant, double amount, String category) async {
    await http.post(
      Uri.parse('$baseUrl/api/sms/confirm/$id'),
      headers: _headers,
      body: jsonEncode({'merchant': merchant, 'amount': amount, 'category': category}),
    );
  }

  Future<void> rejectSms(int id) async {
    await http.post(Uri.parse('$baseUrl/api/sms/reject/$id'), headers: _headers);
  }

  Future<Map<String, dynamic>> checkAffordability(String query) async {
    final res = await http.post(
      Uri.parse('$baseUrl/api/affordability/check'),
      headers: _headers,
      body: jsonEncode({'query': query}),
    );
    return jsonDecode(res.body);
  }

  Future<void> createSavingsGoal(String itemName, double targetAmount, int months) async {
    await http.post(
      Uri.parse('$baseUrl/api/affordability/goals'),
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
      Uri.parse('$baseUrl/api/affordability/remind'),
      headers: _headers,
      body: jsonEncode({'item_name': itemName, 'price': price, 'days_from_now': 7}),
    );
  }

  Future<Map<String, dynamic>> getLedgerSummary() async {
    final res = await http.get(Uri.parse('$baseUrl/api/ledger/summary'), headers: _headers);
    return jsonDecode(res.body);
  }

  Future<void> addLedgerPerson(String name, double openingBalance) async {
    await http.post(
      Uri.parse('$baseUrl/api/ledger/people'),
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
      Uri.parse('$baseUrl/api/transactions/$txId/owner'),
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
      Uri.parse('$baseUrl/api/ledger/bulk-tag'),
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
      Uri.parse('$baseUrl/api/ledger/rules'),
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
}

