import 'dart:convert';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

class LocalCacheService {
  Database? _db;

  Future<Database> _open() async {
    if (_db != null) return _db!;
    final dbPath = await getDatabasesPath();
    final fullPath = p.join(dbPath, 'paypilot_cache.db');
    _db = await openDatabase(
      fullPath,
      version: 1,
      onCreate: (db, version) async {
        await db.execute('''
          CREATE TABLE kv_cache (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
          )
        ''');
        await db.execute('''
          CREATE TABLE entities (
            entity TEXT NOT NULL,
            id INTEGER NOT NULL,
            client_uuid TEXT,
            data TEXT NOT NULL,
            updated_at TEXT,
            deleted_at TEXT,
            PRIMARY KEY (entity, id)
          )
        ''');
        await db.execute('''
          CREATE TABLE offline_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_uuid TEXT NOT NULL,
            idempotency_key TEXT NOT NULL,
            entity TEXT NOT NULL,
            action TEXT NOT NULL,
            record_id INTEGER,
            payload TEXT NOT NULL,
            base_updated_at TEXT,
            client_updated_at TEXT NOT NULL,
            created_at TEXT NOT NULL
          )
        ''');
      },
    );
    return _db!;
  }

  Future<void> setKv(String key, dynamic value) async {
    final db = await _open();
    await db.insert(
      'kv_cache',
      {
        'key': key,
        'value': jsonEncode(value),
        'updated_at': DateTime.now().toUtc().toIso8601String(),
      },
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  Future<dynamic> getKv(String key) async {
    final db = await _open();
    final rows = await db.query('kv_cache', where: 'key = ?', whereArgs: [key], limit: 1);
    if (rows.isEmpty) return null;
    return jsonDecode(rows.first['value'] as String);
  }

  Future<int?> getCursor() async {
    final val = await getKv('sync_cursor');
    if (val is int) return val;
    if (val is num) return val.toInt();
    return null;
  }

  Future<void> setCursor(int cursor) => setKv('sync_cursor', cursor);

  Future<void> upsertEntity(String entity, Map<String, dynamic> record) async {
    final db = await _open();
    final id = record['id'];
    if (id == null) return;
    await db.insert(
      'entities',
      {
        'entity': entity,
        'id': (id as num).toInt(),
        'client_uuid': record['client_uuid']?.toString(),
        'data': jsonEncode(record),
        'updated_at': record['updated_at']?.toString(),
        'deleted_at': record['deleted_at']?.toString(),
      },
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  Future<void> replaceEntities(String entity, List<dynamic> items) async {
    final db = await _open();
    final batch = db.batch();
    batch.delete('entities', where: 'entity = ?', whereArgs: [entity]);
    for (final raw in items) {
      if (raw is! Map) continue;
      final record = Map<String, dynamic>.from(raw);
      final id = record['id'];
      if (id == null) continue;
      batch.insert(
        'entities',
        {
          'entity': entity,
          'id': (id as num).toInt(),
          'client_uuid': record['client_uuid']?.toString(),
          'data': jsonEncode(record),
          'updated_at': record['updated_at']?.toString(),
          'deleted_at': record['deleted_at']?.toString(),
        },
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    }
    await batch.commit(noResult: true);
  }

  Future<void> markDeleted(String entity, int id, {String? deletedAt}) async {
    final db = await _open();
    await db.delete('entities', where: 'entity = ? AND id = ?', whereArgs: [entity, id]);
  }

  Future<List<Map<String, dynamic>>> getEntities(String entity) async {
    final db = await _open();
    final rows = await db.query(
      'entities',
      where: 'entity = ? AND deleted_at IS NULL',
      whereArgs: [entity],
      orderBy: 'id DESC',
    );
    return rows.map((r) => Map<String, dynamic>.from(jsonDecode(r['data'] as String) as Map)).toList();
  }

  Future<void> enqueueOperation({
    required String clientUuid,
    required String idempotencyKey,
    required String entity,
    required String action,
    int? recordId,
    required Map<String, dynamic> payload,
    String? baseUpdatedAt,
  }) async {
    final db = await _open();
    final now = DateTime.now().toUtc().toIso8601String();
    await db.insert('offline_queue', {
      'client_uuid': clientUuid,
      'idempotency_key': idempotencyKey,
      'entity': entity,
      'action': action,
      'record_id': recordId,
      'payload': jsonEncode(payload),
      'base_updated_at': baseUpdatedAt,
      'client_updated_at': now,
      'created_at': now,
    });
  }

  Future<List<Map<String, dynamic>>> getPendingOperations() async {
    final db = await _open();
    return db.query('offline_queue', orderBy: 'id ASC');
  }

  Future<int> pendingCount() async {
    final db = await _open();
    final res = await db.rawQuery('SELECT COUNT(*) AS cnt FROM offline_queue');
    return Sqflite.firstIntValue(res) ?? 0;
  }

  Future<void> deleteQueuedOperation(int queueId) async {
    final db = await _open();
    await db.delete('offline_queue', where: 'id = ?', whereArgs: [queueId]);
  }

  Future<void> clearAll() async {
    final db = await _open();
    await db.delete('kv_cache');
    await db.delete('entities');
    await db.delete('offline_queue');
  }
}

