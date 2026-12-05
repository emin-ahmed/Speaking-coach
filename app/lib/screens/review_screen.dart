import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../l10n/app_localizations.dart';
import '../review/review_notifier.dart';
import '../review/review_state.dart';
import '../widgets/mic_button.dart';

class ReviewScreen extends ConsumerWidget {
  const ReviewScreen({super.key});

  String? _message(AppLocalizations l10n, ReviewMessage? m) => switch (m) {
    null => null,
    ReviewMessage.noSpeech => l10n.noSpeech,
    ReviewMessage.weakConnection => l10n.weakConnection,
    ReviewMessage.unavailable => l10n.coachUnavailable,
    ReviewMessage.micPermission => l10n.micPermission,
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final state = ref.watch(reviewProvider);
    final notifier = ref.read(reviewProvider.notifier);

    Widget home() => FilledButton(
      onPressed: () => context.go('/'),
      child: Text(l10n.backHome),
    );

    Widget centered(List<Widget> children) => Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(mainAxisSize: MainAxisSize.min, children: children),
      ),
    );

    final Widget body;
    switch (state.phase) {
      case ReviewPhase.loading:
        body = const Center(child: CircularProgressIndicator());
      case ReviewPhase.loadFailed:
        body = centered([
          Text(l10n.errorGeneric, textAlign: TextAlign.center),
          const SizedBox(height: 16),
          FilledButton(onPressed: notifier.reload, child: Text(l10n.retry)),
        ]);
      case ReviewPhase.empty:
        body = centered([
          Text(l10n.reviewEmpty, style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 16),
          home(),
        ]);
      case ReviewPhase.done:
        body = centered([
          Text(
            l10n.reviewDoneTitle,
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: 8),
          Text(l10n.reviewDoneCounts(state.correct, state.incorrect)),
          const SizedBox(height: 16),
          home(),
        ]);
      default:
        body = _Item(
          state: state,
          notifier: notifier,
          message: _message(l10n, state.message),
        );
    }

    return Scaffold(
      appBar: AppBar(title: Text(l10n.reviewTitle)),
      body: SafeArea(child: body),
    );
  }
}

class _Item extends StatelessWidget {
  const _Item({required this.state, required this.notifier, this.message});
  final ReviewState state;
  final ReviewNotifier notifier;
  final String? message;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final theme = Theme.of(context);
    final item = state.current!;
    final phase = state.phase;
    final result = state.result;
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        children: [
          Text(
            l10n.reviewProgress(state.index + 1, state.items.length),
            style: theme.textTheme.labelLarge,
          ),
          const SizedBox(height: 16),
          Expanded(
            child: ListView(
              children: [
                if (item.explanation != null)
                  Directionality(
                    textDirection: TextDirection.rtl,
                    child: SizedBox(
                      width: double.infinity,
                      child: Text(
                        item.explanation!,
                        style: theme.textTheme.titleMedium,
                      ),
                    ),
                  ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        item.corrected,
                        style: theme.textTheme.headlineSmall,
                      ),
                    ),
                    if (item.audioUrl != null)
                      IconButton(
                        icon: const Icon(Icons.volume_up),
                        tooltip: l10n.playAudio,
                        onPressed: notifier.play,
                      ),
                  ],
                ),
                if (result != null) ...[
                  const SizedBox(height: 16),
                  Text(
                    result.correct ? l10n.reviewCorrect : l10n.reviewIncorrect,
                    style: theme.textTheme.titleMedium?.copyWith(
                      color: result.correct
                          ? theme.colorScheme.primary
                          : theme.colorScheme.error,
                    ),
                  ),
                  Text(l10n.reviewHeard(result.said)),
                ],
              ],
            ),
          ),
          if (message != null && phase != ReviewPhase.result)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(
                message!,
                textAlign: TextAlign.center,
                style: TextStyle(color: theme.colorScheme.error),
              ),
            ),
          if (phase == ReviewPhase.result)
            FilledButton(onPressed: notifier.next, child: Text(l10n.reviewNext))
          else if (phase == ReviewPhase.retry)
            FilledButton(onPressed: notifier.retry, child: Text(l10n.retry))
          else if (phase == ReviewPhase.sending)
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
                const SizedBox(width: 8),
                Text(l10n.sending),
              ],
            )
          else ...[
            Text(l10n.reviewHoldToSay),
            const SizedBox(height: 8),
            MicButton(
              enabled:
                  phase == ReviewPhase.ready || phase == ReviewPhase.recording,
              recording: phase == ReviewPhase.recording,
              onStart: notifier.startRecording,
              onStop: notifier.stopRecording,
            ),
          ],
        ],
      ),
    );
  }
}
