import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'api/api_client.dart';
import 'api/models.dart';
import 'auth/auth.dart';
import 'l10n/app_localizations.dart';

/// Starts a practice session for a scenario. The state is true while a
/// start is in flight, which is also the guard against double taps.
class SessionStarter extends Notifier<bool> {
  @override
  bool build() => false;

  Future<void> start(BuildContext context, String scenarioId) async {
    if (state) return;
    state = true;
    final l10n = AppLocalizations.of(context);
    final messenger = ScaffoldMessenger.of(context);
    final router = GoRouter.of(context);
    try {
      final res = await ref
          .read(apiClientProvider)
          .post('/sessions', body: {'scenario_id': scenarioId});
      final start = SessionStart.fromJson(res);
      router.go('/session/${start.session.id}', extra: start);
    } on ApiError catch (e) {
      if (e.status == 403 && e.code == 'consent_required') {
        ref.invalidate(meProvider);
        router.go('/consent');
      } else {
        messenger.showSnackBar(
          SnackBar(content: Text(l10n.sessionStartFailed)),
        );
      }
    } on NetworkError {
      messenger.showSnackBar(SnackBar(content: Text(l10n.errorGeneric)));
    } finally {
      state = false;
    }
  }
}

final sessionStarterProvider = NotifierProvider<SessionStarter, bool>(
  SessionStarter.new,
);
