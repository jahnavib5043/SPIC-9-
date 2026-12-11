import 'package:intl/intl.dart';

String formatInr(num value) {
  final fmt = NumberFormat.currency(locale: 'en_IN', symbol: '₹', decimalDigits: 0);
  return fmt.format(value);
}

class TransactionModel {
  final int id;
  final double amount;
  final String category;
  final String merchant;
  final String paymentMethod;
  final String transactionDate;
  final String txType;
  final String? notes;
  final String? ownerType;
  final int? ledgerPersonId;
  final double splitPercent;

  TransactionModel({
    required this.id,
    required this.amount,
    required this.category,
    required this.merchant,
    required this.paymentMethod,
    required this.transactionDate,
    required this.txType,
    this.notes,
    this.ownerType,
    this.ledgerPersonId,
    this.splitPercent = 50.0,
  });

  factory TransactionModel.fromJson(Map<String, dynamic> j) => TransactionModel(
        id: j['id'],
        amount: (j['amount'] as num).toDouble(),
        category: j['category'] ?? 'Other',
        merchant: j['merchant'] ?? '',
        paymentMethod: j['payment_method'] ?? 'UPI',
        transactionDate: j['transaction_date'] ?? '',
        txType: j['tx_type'] ?? 'DEBIT',
        notes: j['notes'],
        ownerType: j['owner_type'],
        ledgerPersonId: j['ledger_person_id'],
        splitPercent: (j['split_percent'] as num?)?.toDouble() ?? 50.0,
      );
}

class SmsQueueItem {
  final int id;
  final String senderId;
  final String rawMessage;
  final double? amount;
  final String txType;
  final String merchant;
  final String category;
  final String? reviewReason;
  final String? extractionSource;

  SmsQueueItem({
    required this.id,
    required this.senderId,
    required this.rawMessage,
    this.amount,
    required this.txType,
    required this.merchant,
    required this.category,
    this.reviewReason,
    this.extractionSource,
  });

  factory SmsQueueItem.fromJson(Map<String, dynamic> j) => SmsQueueItem(
        id: j['id'],
        senderId: j['sender_id'] ?? '',
        rawMessage: j['raw_message'] ?? '',
        amount: j['amount'] != null ? (j['amount'] as num).toDouble() : null,
        txType: j['tx_type'] ?? 'DEBIT',
        merchant: j['merchant'] ?? 'Unknown',
        category: j['category'] ?? 'Other',
        reviewReason: j['review_reason'],
        extractionSource: j['extraction_source'],
      );
}

