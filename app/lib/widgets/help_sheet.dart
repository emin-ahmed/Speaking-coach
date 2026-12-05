import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../api/api_client.dart';
import '../conversation/conv_notifier.dart';
import '../conversation/conv_state.dart';
import '../l10n/app_localizations.dart';
import 'mic_button.dart';

/// Bottom sheet: ask a question in Arabic or Latin script, typed or spoken.
class HelpSheet extends ConsumerStatefulWidget {
  const HelpSheet({super.key, required this.args});
  final ConvArgs args;

  @override
  ConsumerState<HelpSheet> createState() => _HelpSheetState();
}

class _HelpSheetState extends ConsumerState<HelpSheet> {
  final _controller = TextEditingController();
  String _clientTurnId = const Uuid().v4();
  String? _sentText;
  bool _sending = false;
  Object? _error;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final text = _controller.text.trim();
    if (text.isEmpty || _sending) return;
    // The server answers a repeated id with the old reply, so a changed
    // text needs a fresh id; an unchanged retry keeps it.
    if (_sentText != null && _sentText != text) {
      _clientTurnId = const Uuid().v4();
    }
    _sentText = text;
    setState(() {
      _sending = true;
      _error = null;
    });
    final navigator = Navigator.of(context);
    final error = await ref
        .read(convProvider(widget.args).notifier)
        .sendTypedHelp(text, _clientTurnId);
    if (!mounted) return;
    if (error == null) {
      navigator.pop();
    } else {
      setState(() {
        _sending = false;
        _error = error;
      });
    }
  }

  String _errorText(AppLocalizations l10n) {
    final e = _error;
    if (e is NetworkError) return l10n.weakConnection;
    if (e is ApiError && e.status == 409 && e.code == 'turn_in_progress') {
      return l10n.weakConnection;
    }
    if (e is ApiError && e.status == 422 && e.code == 'bad_request') {
      return l10n.helpTooLong;
    }
    return l10n.coachUnavailable;
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final notifier = ref.read(convProvider(widget.args).notifier);
    final phase = ref.watch(convProvider(widget.args).select((s) => s.phase));
    // Stays enabled while recording, or the release event never arrives.
    final micOk =
        !_sending &&
        (phase == Phase.idle ||
            phase == Phase.playing ||
            phase == Phase.recording);
    return Padding(
      padding: EdgeInsets.fromLTRB(
        16,
        16,
        16,
        16 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            l10n.helpSheetTitle,
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _controller,
            enabled: !_sending,
            minLines: 1,
            maxLines: 4,
            maxLength: 500,
            textDirection: TextDirection.rtl,
            decoration: InputDecoration(
              hintText: l10n.helpFieldHint,
              border: const OutlineInputBorder(),
              counterText: '',
            ),
          ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                _errorText(l10n),
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            ),
          const SizedBox(height: 12),
          Row(
            children: [
              MicButton(
                size: 48,
                enabled: micOk,
                recording: phase == Phase.recording,
                onStart: () => notifier.startRecording(help: true),
                onStop: () async {
                  final navigator = Navigator.of(context);
                  await notifier.stopRecording();
                  if (navigator.mounted) navigator.pop();
                },
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  l10n.helpMicHint,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
              FilledButton(
                onPressed: _sending ? null : _send,
                child: _sending
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : Text(_error == null ? l10n.helpSend : l10n.retry),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
