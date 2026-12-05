import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../api/api_client.dart';
import '../auth/auth.dart';
import '../l10n/app_localizations.dart';

/// Privacy actions promised by the consent screen: delete the recordings, or
/// the whole account. Each one asks for confirmation first.
class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  Future<bool> _confirm(BuildContext context, String message) async {
    final l10n = AppLocalizations.of(context);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        content: Text(message),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: Text(l10n.cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: Text(l10n.confirmDelete),
          ),
        ],
      ),
    );
    return ok ?? false;
  }

  Future<void> _deleteRecordings(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context);
    final messenger = ScaffoldMessenger.of(context);
    if (!await _confirm(context, l10n.deleteRecordingsConfirm)) return;
    try {
      final j = await ref.read(apiClientProvider).delete('/me/recordings');
      final count = (j['deleted'] as num?)?.toInt() ?? 0;
      messenger.showSnackBar(
        SnackBar(content: Text(l10n.deleteRecordingsDone(count))),
      );
    } on ApiError {
      messenger.showSnackBar(SnackBar(content: Text(l10n.deleteFailed)));
    } on NetworkError {
      messenger.showSnackBar(SnackBar(content: Text(l10n.deleteFailed)));
    }
  }

  Future<void> _deleteAccount(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context);
    final messenger = ScaffoldMessenger.of(context);
    final router = GoRouter.of(context);
    if (!await _confirm(context, l10n.deleteAccountConfirm)) return;
    try {
      await ref.read(apiClientProvider).delete('/me');
    } on ApiError {
      messenger.showSnackBar(SnackBar(content: Text(l10n.deleteFailed)));
      return;
    } on NetworkError {
      messenger.showSnackBar(SnackBar(content: Text(l10n.deleteFailed)));
      return;
    }
    // The account is gone: forget its token. The dev sign-in then creates a
    // fresh user, and the router sends it to the consent screen.
    await ref.read(authProvider).clear();
    ref.invalidate(meProvider);
    router.go('/');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.settingsTitle)),
      body: ListView(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
            child: Text(
              l10n.settingsPrivacyTitle,
              style: Theme.of(context).textTheme.titleMedium,
            ),
          ),
          ListTile(
            leading: const Icon(Icons.mic_off),
            title: Text(l10n.deleteRecordings),
            onTap: () => _deleteRecordings(context, ref),
          ),
          ListTile(
            leading: Icon(
              Icons.delete_forever,
              color: Theme.of(context).colorScheme.error,
            ),
            title: Text(l10n.deleteAccount),
            onTap: () => _deleteAccount(context, ref),
          ),
        ],
      ),
    );
  }
}
