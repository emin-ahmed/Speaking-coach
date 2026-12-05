import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'api/models.dart';
import 'auth/auth.dart';
import 'l10n/app_localizations.dart';
import 'screens/consent_screen.dart';
import 'screens/conversation_screen.dart';
import 'screens/feedback_screen.dart';
import 'screens/home_screen.dart';
import 'screens/notebook_screen.dart';
import 'screens/review_screen.dart';
import 'screens/settings_screen.dart';

/// Shown while the user is loading (or failed to load).
class BootScreen extends ConsumerWidget {
  const BootScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final me = ref.watch(meProvider);
    return Scaffold(
      body: Center(
        child: me.hasError
            ? Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(l10n.errorGeneric),
                  TextButton(
                    onPressed: () => ref.invalidate(meProvider),
                    child: Text(l10n.retry),
                  ),
                ],
              )
            : Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const CircularProgressIndicator(),
                  const SizedBox(height: 16),
                  Text(l10n.loading),
                ],
              ),
      ),
    );
  }
}

final routerProvider = Provider<GoRouter>((ref) {
  final refresh = ValueNotifier<int>(0);
  ref.listen(meProvider, (_, _) => refresh.value++);
  ref.onDispose(refresh.dispose);

  String? redirect(BuildContext context, GoRouterState state) {
    final me = ref.read(meProvider);
    final at = state.matchedLocation;
    final user = me.value;
    if (user == null) return at == '/start' ? null : '/start';
    if (user.recordingConsentAt == null) {
      return at == '/consent' ? null : '/consent';
    }
    if (at == '/start' || at == '/consent') return '/';
    return null;
  }

  return GoRouter(
    refreshListenable: refresh,
    redirect: redirect,
    routes: [
      GoRoute(path: '/', builder: (_, _) => const HomeScreen()),
      GoRoute(path: '/start', builder: (_, _) => const BootScreen()),
      GoRoute(path: '/consent', builder: (_, _) => const ConsentScreen()),
      GoRoute(
        path: '/session/:id',
        builder: (_, state) => ConversationScreen(
          sessionId: state.pathParameters['id']!,
          start: state.extra is SessionStart
              ? state.extra as SessionStart
              : null,
        ),
        routes: [
          GoRoute(
            path: 'feedback',
            builder: (_, state) => FeedbackScreen(
              sessionId: state.pathParameters['id']!,
              scenarioId: state.uri.queryParameters['scenario'],
              initial: state.extra is FeedbackResult
                  ? state.extra as FeedbackResult
                  : null,
            ),
          ),
        ],
      ),
      GoRoute(path: '/notebook', builder: (_, _) => const NotebookScreen()),
      GoRoute(path: '/review', builder: (_, _) => const ReviewScreen()),
      GoRoute(path: '/settings', builder: (_, _) => const SettingsScreen()),
    ],
  );
});
