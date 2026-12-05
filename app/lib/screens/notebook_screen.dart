import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../home_providers.dart';
import '../l10n/app_localizations.dart';
import '../widgets/play_button.dart';

class NotebookScreen extends ConsumerWidget {
  const NotebookScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final language = ref.watch(practiceLanguageProvider);
    final tabs = [
      ('to_review', l10n.notebookTabToReview, l10n.notebookEmptyToReview),
      ('all', l10n.notebookTabAll, l10n.notebookEmptyAll),
      ('mastered', l10n.notebookTabMastered, l10n.notebookEmptyMastered),
    ];
    return DefaultTabController(
      length: tabs.length,
      child: Scaffold(
        appBar: AppBar(
          title: Text(l10n.notebookTitle),
          bottom: TabBar(tabs: [for (final t in tabs) Tab(text: t.$2)]),
        ),
        body: TabBarView(
          children: [
            for (final t in tabs)
              _MistakeList(filter: t.$1, language: language, empty: t.$3),
          ],
        ),
      ),
    );
  }
}

class _MistakeList extends ConsumerWidget {
  const _MistakeList({
    required this.filter,
    required this.language,
    required this.empty,
  });
  final String filter;
  final String language;
  final String empty;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final key = (filter: filter, language: language);
    return ref
        .watch(mistakesProvider(key))
        .when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (_, _) => Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(l10n.errorGeneric),
                TextButton(
                  onPressed: () => ref.invalidate(mistakesProvider(key)),
                  child: Text(l10n.retry),
                ),
              ],
            ),
          ),
          data: (items) => items.isEmpty
              ? Center(child: Text(empty))
              : ListView(
                  padding: const EdgeInsets.all(12),
                  children: [for (final m in items) _MistakeRow(mistake: m)],
                ),
        );
  }
}

class _MistakeRow extends StatelessWidget {
  const _MistakeRow({required this.mistake});
  final Mistake mistake;

  @override
  Widget build(BuildContext context) {
    final m = mistake;
    return Card(
      child: ListTile(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (m.original != null)
              Text(
                m.original!,
                style: const TextStyle(decoration: TextDecoration.lineThrough),
              ),
            Text(
              m.corrected,
              style: const TextStyle(fontWeight: FontWeight.bold),
            ),
          ],
        ),
        subtitle: m.explanation == null
            ? null
            : Directionality(
                textDirection: TextDirection.rtl,
                child: SizedBox(
                  width: double.infinity,
                  child: Text(m.explanation!),
                ),
              ),
        trailing: m.audioUrl == null ? null : PlayButton(url: m.audioUrl!),
      ),
    );
  }
}
