import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../audio/player.dart';
import '../l10n/app_localizations.dart';

/// Plays one audio url; stops it when the row leaves the screen.
class PlayButton extends ConsumerStatefulWidget {
  const PlayButton({super.key, required this.url});
  final String url;

  @override
  ConsumerState<PlayButton> createState() => _PlayButtonState();
}

class _PlayButtonState extends ConsumerState<PlayButton> {
  late final AudioQueue _player = ref.read(audioQueueProvider);
  bool _played = false;

  @override
  void dispose() {
    if (_played) _player.stop();
    super.dispose();
  }

  Future<void> _play() async {
    _played = true;
    try {
      await _player.stop();
      await _player.play([widget.url]);
    } catch (_) {
      // A failed playback is not worth interrupting the screen for.
    }
  }

  @override
  Widget build(BuildContext context) => IconButton(
    icon: const Icon(Icons.volume_up),
    tooltip: AppLocalizations.of(context).playAudio,
    onPressed: _play,
  );
}
