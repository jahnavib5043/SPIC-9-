import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../services/api_service.dart';

class SyncStatusChip extends StatelessWidget {
  const SyncStatusChip({super.key});

  @override
  Widget build(BuildContext context) {
    final api = context.watch<ApiService>();
    final status = api.syncStatus;

    Color bg;
    Color fg;
    IconData icon;
    switch (status) {
      case SyncStatus.syncing:
        bg = Colors.amber.withOpacity(0.18);
        fg = Colors.amberAccent;
        icon = Icons.sync_rounded;
        break;
      case SyncStatus.offlinePending:
        bg = Colors.deepOrange.withOpacity(0.2);
        fg = Colors.orangeAccent;
        icon = Icons.cloud_off_rounded;
        break;
      case SyncStatus.syncedJustNow:
        bg = Colors.tealAccent.withOpacity(0.14);
        fg = Colors.tealAccent;
        icon = Icons.cloud_done_rounded;
        break;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: fg.withOpacity(0.35)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 13, color: fg),
          const SizedBox(width: 5),
          Text(
            api.syncStatusLabel,
            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: fg),
          ),
        ],
      ),
    );
  }
}

