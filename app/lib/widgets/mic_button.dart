import 'package:material_ui/material_ui.dart';

/// Hold to talk: recording runs while the finger is down.
class MicButton extends StatelessWidget {
  const MicButton({
    super.key,
    required this.enabled,
    required this.recording,
    required this.onStart,
    required this.onStop,
    this.size = 72,
  });
  final bool enabled;
  final bool recording;
  final VoidCallback onStart;
  final VoidCallback onStop;
  final double size;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final bg = !enabled
        ? scheme.surfaceContainerHighest
        : recording
        ? scheme.error
        : scheme.primary;
    return GestureDetector(
      onLongPressStart: enabled ? (_) => onStart() : null,
      onLongPressEnd: enabled ? (_) => onStop() : null,
      child: Container(
        key: const Key('mic'),
        width: size,
        height: size,
        decoration: BoxDecoration(color: bg, shape: BoxShape.circle),
        child: Icon(
          recording ? Icons.stop : Icons.mic,
          size: size / 2,
          color: enabled ? scheme.onPrimary : scheme.outline,
        ),
      ),
    );
  }
}
