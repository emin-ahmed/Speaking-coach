import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../home_providers.dart';
import '../l10n/app_localizations.dart';
import '../session_starter.dart';
import '../widgets/review_card.dart';

class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final language = ref.watch(practiceLanguageProvider);
    final scenarios = ref.watch(scenariosProvider(language));
    final starting = ref.watch(sessionStarterProvider);
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.homeTitle),
        actions: [
          IconButton(
            icon: const Icon(Icons.menu_book),
            tooltip: l10n.notebookLink,
            onPressed: () => context.push('/notebook'),
          ),
          IconButton(
            icon: const Icon(Icons.settings),
            tooltip: l10n.settingsTooltip,
            onPressed: () => context.push('/settings'),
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
                            onTap: starting
                                ? null
                                : () => ref
                                      .read(sessionStarterProvider.notifier)
                                      .start(context, s.id),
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
