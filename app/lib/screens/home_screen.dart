import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../auth/auth.dart';
import '../home_providers.dart';
import '../l10n/app_localizations.dart';
import '../widgets/review_card.dart';

class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  bool _starting = false;

  Future<void> _start(Scenario s) async {
    if (_starting) return;
    setState(() => _starting = true);
    final l10n = AppLocalizations.of(context);
    final messenger = ScaffoldMessenger.of(context);
    final router = GoRouter.of(context);
    try {
      final res = await ref.read(apiClientProvider).post('/sessions', {
        'scenario_id': s.id,
      });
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
      if (mounted) setState(() => _starting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final language = ref.watch(practiceLanguageProvider);
    final scenarios = ref.watch(scenariosProvider(language));
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.homeTitle),
        actions: [
          IconButton(
            icon: const Icon(Icons.menu_book),
            tooltip: l10n.notebookLink,
            onPressed: () => context.push('/notebook'),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SegmentedButton<String>(
            segments: [
              ButtonSegment(value: 'fr', label: Text(l10n.languageFrench)),
              ButtonSegment(value: 'en', label: Text(l10n.languageEnglish)),
            ],
            selected: {language},
            onSelectionChanged: (s) =>
                ref.read(practiceLanguageProvider.notifier).set(s.first),
          ),
          const SizedBox(height: 16),
          ReviewCard(language: language),
          const SizedBox(height: 8),
          Text(
            l10n.scenariosTitle,
            style: Theme.of(context).textTheme.titleMedium,
          ),
          scenarios.when(
            loading: () => const Padding(
              padding: EdgeInsets.all(24),
              child: Center(child: CircularProgressIndicator()),
            ),
            error: (_, _) => Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                children: [
                  Text(l10n.errorGeneric),
                  TextButton(
                    onPressed: () =>
                        ref.invalidate(scenariosProvider(language)),
                    child: Text(l10n.retry),
                  ),
                ],
              ),
            ),
            data: (items) => items.isEmpty
                ? Padding(
                    padding: const EdgeInsets.all(24),
                    child: Center(child: Text(l10n.scenariosEmpty)),
                  )
                : Column(
                    children: [
                      for (final s in items)
                        Card(
                          child: ListTile(
                            title: Text(s.title),
                            subtitle: Text(s.goal),
                            onTap: _starting ? null : () => _start(s),
                          ),
                        ),
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}
