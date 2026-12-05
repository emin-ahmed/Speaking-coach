import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api/models.dart';
import 'auth/auth.dart';

const _languageKey = 'practice_language';

/// Practice language ('fr' or 'en'), persisted in secure storage.
class PracticeLanguage extends Notifier<String> {
  @override
  String build() {
    _load();
    return 'fr';
  }

  Future<void> _load() async {
    try {
      final v = await ref.read(secureStorageProvider).read(key: _languageKey);
      if (ref.mounted && (v == 'fr' || v == 'en')) state = v!;
    } catch (_) {
      // Storage unavailable: keep the default.
    }
  }

  Future<void> set(String language) async {
    state = language;
    try {
      await ref
          .read(secureStorageProvider)
          .write(key: _languageKey, value: language);
    } catch (_) {
      // The choice still applies for this run.
    }
  }
}

final practiceLanguageProvider = NotifierProvider<PracticeLanguage, String>(
  PracticeLanguage.new,
);

final reviewSummaryProvider = FutureProvider.family<ReviewSummary, String>((
  ref,
  language,
) async {
  final res = await ref
      .watch(apiClientProvider)
      .get('/reviews/summary?language=$language');
  return ReviewSummary.fromJson(res);
});

final scenariosProvider = FutureProvider.family<List<Scenario>, String>((
  ref,
  language,
) async {
  final res = await ref
      .watch(apiClientProvider)
      .get('/scenarios?language=$language');
  return (res['items'] as List)
      .map((s) => Scenario.fromJson(s as Map<String, dynamic>))
      .toList();
});

/// Notebook list for a filter (`to_review`, `all`, `mastered`).
final mistakesProvider = FutureProvider.autoDispose
    .family<List<Mistake>, ({String filter, String language})>((
      ref,
      key,
    ) async {
      final res = await ref
          .watch(apiClientProvider)
          .get('/mistakes?filter=${key.filter}&language=${key.language}');
      return (res['items'] as List)
          .map((m) => Mistake.fromJson(m as Map<String, dynamic>))
          .toList();
    });
