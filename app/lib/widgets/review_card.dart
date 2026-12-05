import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../home_providers.dart';
import '../l10n/app_localizations.dart';

class ReviewCard extends ConsumerWidget {
  const ReviewCard({super.key, required this.language});
  final String language;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final summary = ref.watch(reviewSummaryProvider(language)).value;
    if (summary == null || summary.dueCount == 0) {
      return const SizedBox.shrink();
    }
    final l10n = AppLocalizations.of(context);
    return Card(
      child: ListTile(
        leading: const Icon(Icons.replay),
        title: Text(l10n.reviewCardTitle(summary.dueCount, summary.minutes)),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => context.push('/review'),
      ),
    );
  }
}
