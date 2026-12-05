import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../conversation/conv_notifier.dart';
import '../auth/auth.dart';
import '../conversation/conv_state.dart';
import '../conversation/save_phrase.dart';
import '../l10n/app_localizations.dart';
import '../widgets/help_sheet.dart';
import '../widgets/mic_button.dart';
import '../widgets/turn_bubble.dart';

class ConversationScreen extends StatelessWidget {
  const ConversationScreen({super.key, required this.sessionId, this.start});
  final String sessionId;

  /// Opening turns passed by the router via `extra`. Null after an app
  /// restart: there is no endpoint to reload a session.
  final SessionStart? start;

  @override
  Widget build(BuildContext context) {
    final start = this.start;
    if (start == null) return const _LostSession();
    return _LiveConversation(
      args: ConvArgs(sessionId, start.turns),
      scenarioId: start.session.scenarioId,
    );
  }
}

class _LostSession extends StatelessWidget {
  const _LostSession();

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.sessionTitle)),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(l10n.sessionLost, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              FilledButton(
                onPressed: () => context.go('/'),
                child: Text(l10n.backHome),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _LiveConversation extends ConsumerStatefulWidget {
  const _LiveConversation({required this.args, required this.scenarioId});
  final ConvArgs args;
  final String scenarioId;

  @override
  ConsumerState<_LiveConversation> createState() => _LiveConversationState();
}

class _LiveConversationState extends ConsumerState<_LiveConversation> {
  final _scroll = ScrollController();
  bool _endFailed = false;
  bool _ending = false;

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _endSession() async {
    if (_ending) return;
    setState(() {
      _ending = true;
      _endFailed = false;
    });
    final router = GoRouter.of(context);
    try {
      final result = await ref
          .read(convProvider(widget.args).notifier)
          .endSession();
      router.go(
        '/session/${widget.args.sessionId}/feedback'
        '?scenario=${Uri.encodeQueryComponent(widget.scenarioId)}',
        extra: result,
      );
    } on NetworkError {
      // The server may well have finished: the feedback screen loads (and
      // polls) the result itself.
      router.go(
        '/session/${widget.args.sessionId}/feedback'
        '?scenario=${Uri.encodeQueryComponent(widget.scenarioId)}',
      );
    } catch (_) {
      if (mounted) setState(() => _endFailed = true);
    } finally {
      if (mounted) setState(() => _ending = false);
    }
  }

  Future<void> _save(Turn turn) async {
    final l10n = AppLocalizations.of(context);
    final messenger = ScaffoldMessenger.of(context);
    final outcome = await savePhrase(ref.read(apiClientProvider), turn);
    messenger.showSnackBar(
      SnackBar(
        content: Text(switch (outcome) {
          SaveOutcome.saved => l10n.savedToNotebook,
          SaveOutcome.tooLong => l10n.saveTooLong,
          SaveOutcome.failed => l10n.saveFailed,
        }),
      ),
    );
  }

  void _scrollToEnd() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) {
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 200),
          curve: Curves.easeOut,
        );
      }
    });
  }

  String? _messageText(AppLocalizations l10n, ConvMessage? m) => switch (m) {
    null => null,
    ConvMessage.noSpeech => l10n.noSpeech,
    ConvMessage.weakConnection => l10n.weakConnection,
    ConvMessage.coachUnavailable => l10n.coachUnavailable,
    ConvMessage.audioTooLong => l10n.audioTooLong,
    ConvMessage.micPermission => l10n.micPermission,
    ConvMessage.limitDuration => l10n.limitDuration,
    ConvMessage.limitTurns => l10n.limitTurns,
    ConvMessage.limitCost => l10n.limitCost,
  };

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final args = widget.args;
    final state = ref.watch(convProvider(args));
    final notifier = ref.read(convProvider(args).notifier);

    ref.listen(convProvider(args), (prev, next) {
      if (next.turns.length != prev?.turns.length) _scrollToEnd();
      if (prev?.phase != Phase.ended && next.phase == Phase.ended) {
        final why = _messageText(l10n, next.message);
        if (why != null) {
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text(why)));
        }
        _endSession();
      }
    });

    final phase = state.phase;
    final ended = phase == Phase.ended;
    final canAct = phase == Phase.idle;
    final micEnabled =
        phase == Phase.idle ||
        phase == Phase.playing ||
        phase == Phase.recording;
    final message = _messageText(l10n, state.message);

    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.sessionTitle),
        actions: [
          TextButton(
            onPressed: ended || phase == Phase.sending ? null : notifier.finish,
            child: Text(l10n.finishButton),
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: ListView(
                controller: _scroll,
                padding: const EdgeInsets.all(12),
                children: [
                  for (final t in state.turns)
                    TurnBubble(
                      turn: t,
                      onLongPress: savableText(t) == null
                          ? null
                          : () => _save(t),
                    ),
                  if (phase == Phase.sending)
                    Padding(
                      padding: const EdgeInsets.all(8),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          ),
                          const SizedBox(width: 8),
                          Text(l10n.sending),
                        ],
                      ),
                    ),
                ],
              ),
            ),
            if (message != null && !ended)
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Text(
                  message,
                  textAlign: TextAlign.center,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ),
            if (phase == Phase.retry)
              Padding(
                padding: const EdgeInsets.all(8),
                child: FilledButton(
                  onPressed: notifier.retry,
                  child: Text(l10n.retry),
                ),
              ),
            if (ended)
              Padding(
                padding: const EdgeInsets.all(16),
                child: _endFailed
                    ? Column(
                        children: [
                          Text(l10n.endFailed, textAlign: TextAlign.center),
                          const SizedBox(height: 8),
                          FilledButton(
                            onPressed: _endSession,
                            child: Text(l10n.retry),
                          ),
                        ],
                      )
                    : Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          ),
                          const SizedBox(width: 8),
                          Text(l10n.endingSession),
                        ],
                      ),
              )
            else
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 4, 12, 12),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Column(
                      children: [
                        OutlinedButton(
                          onPressed: canAct ? notifier.hint : null,
                          child: Text(l10n.hintButton),
                        ),
                        OutlinedButton(
                          onPressed: canAct || phase == Phase.playing
                              ? notifier.repeat
                              : null,
                          child: Text(l10n.repeatButton),
                        ),
                      ],
                    ),
                    MicButton(
                      enabled: micEnabled,
                      recording: phase == Phase.recording,
                      onStart: notifier.startRecording,
                      onStop: notifier.stopRecording,
                    ),
                    OutlinedButton(
                      onPressed: canAct
                          ? () => showModalBottomSheet<void>(
                              context: context,
                              isScrollControlled: true,
                              builder: (_) => HelpSheet(args: args),
                            )
                          : null,
                      child: Text(l10n.askHelpButton),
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
