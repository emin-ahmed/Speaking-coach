import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../feedback/feedback_notifier.dart';
import '../l10n/app_localizations.dart';
import '../session_starter.dart';
import '../widgets/play_button.dart';

class FeedbackScreen extends ConsumerWidget {
  const FeedbackScreen({
    super.key,
    required this.sessionId,
    this.initial,
    this.scenarioId,
  });
  final String sessionId;

  /// Result of `/end`, passed by the router via `extra`.
  final FeedbackResult? initial;

  /// Scenario of the session (query parameter), for "Pratiquer encore".
  final String? scenarioId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final args = FeedbackArgs(sessionId, initial);
    final state = ref.watch(feedbackProvider(args));
    final notifier = ref.read(feedbackProvider(args).notifier);
    final result = state.result;

    Widget body;
    if (state.loading) {
      body = _Status(busy: true, text: l10n.endingSession);
    } else if (state.error) {
      body = _Status(
        text: l10n.errorGeneric,
        actionLabel: l10n.retry,
        onAction: result?.status == 'feedback_failed'
            ? notifier.regenerate
            : notifier.refresh,
      );
    } else if (result == null) {
      body = _Status(busy: true, text: l10n.endingSession);
    } else if (result.status == 'feedback_failed') {
      body = _Status(
        text: l10n.feedbackFailed,
        actionLabel: l10n.retry,
        onAction: notifier.regenerate,
      );
    } else if (result.status == 'ended') {
      body = state.timedOut
          ? _Status(
              text: l10n.feedbackPending,
              actionLabel: l10n.feedbackRefresh,
              onAction: notifier.refresh,
            )
          : _Status(busy: true, text: l10n.endingSession);
    } else {
      body = _Report(result: result);
    }

    final starting = ref.watch(sessionStarterProvider);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.feedbackTitle)),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(child: body),
            Padding(
              padding: const EdgeInsets.all(12),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: [
                  TextButton(
                    onPressed: () => context.go('/'),
                    child: Text(l10n.backHome),
                  ),
                  if (scenarioId != null)
                    FilledButton(
                      onPressed: starting
                          ? null
                          : () => ref
                                .read(sessionStarterProvider.notifier)
                                .start(context, scenarioId!),
                      child: Text(l10n.practiceAgain),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Status extends StatelessWidget {
  const _Status({
    required this.text,
    this.busy = false,
    this.actionLabel,
    this.onAction,
  });
  final String text;
  final bool busy;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (busy) ...[
            const CircularProgressIndicator(),
            const SizedBox(height: 16),
          ],
          Text(text, textAlign: TextAlign.center),
          if (actionLabel != null) ...[
            const SizedBox(height: 16),
            FilledButton(onPressed: onAction, child: Text(actionLabel!)),
          ],
        ],
      ),
    ),
  );
}

class _Report extends StatelessWidget {
  const _Report({required this.result});
  final FeedbackResult result;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final theme = Theme.of(context);
    final scores = result.scores ?? const <String, dynamic>{};
    final fluency = scores['fluency'];
    final pronunciation = scores['pronunciation'];
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (fluency is num || pronunciation is num)
          Row(
            children: [
              if (fluency is num)
                Expanded(child: _ScoreCard(l10n.feedbackFluency, fluency)),
              if (pronunciation is num)
                Expanded(
                  child: _ScoreCard(l10n.feedbackPronunciation, pronunciation),
                ),
            ],
          ),
        if (result.newWords.isNotEmpty) ...[
          const SizedBox(height: 16),
          Text(l10n.feedbackNewWords, style: theme.textTheme.titleMedium),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [for (final w in result.newWords) Chip(label: Text(w))],
          ),
        ],
        const SizedBox(height: 16),
        Text(l10n.feedbackCorrectionsTitle, style: theme.textTheme.titleMedium),
        if (result.corrections.isEmpty)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Text(l10n.feedbackNoCorrections),
          ),
        for (final c in result.corrections) _CorrectionRow(correction: c),
      ],
    );
  }
}

class _ScoreCard extends StatelessWidget {
  const _ScoreCard(this.label, this.value);
  final String label;
  final num value;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(12),
      child: Column(
        children: [
          Text(
            AppLocalizations.of(context).feedbackScoreOutOf(value.round()),
            style: Theme.of(context).textTheme.headlineMedium,
          ),
          Text(label),
        ],
      ),
    ),
  );
}

class _CorrectionRow extends StatelessWidget {
  const _CorrectionRow({required this.correction});
  final Correction correction;

  @override
  Widget build(BuildContext context) {
    final c = correction;
    return Card(
      child: ListTile(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (c.original != null)
              Text(
                c.original!,
                style: const TextStyle(decoration: TextDecoration.lineThrough),
              ),
            Text(
              c.corrected,
              style: const TextStyle(fontWeight: FontWeight.bold),
            ),
          ],
        ),
        subtitle: c.reason == null
            ? null
            : Directionality(
                textDirection: TextDirection.rtl,
                child: SizedBox(width: double.infinity, child: Text(c.reason!)),
              ),
        trailing: c.audioUrl == null ? null : PlayButton(url: c.audioUrl!),
      ),
    );
  }
}
