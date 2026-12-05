import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../l10n/app_localizations.dart';

class TurnBubble extends StatelessWidget {
  const TurnBubble({super.key, required this.turn});
  final Turn turn;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final isLearner = turn.speaker == 'learner';
    final isHelp = turn.kind == 'help';
    final color = isHelp
        ? scheme.tertiaryContainer
        : isLearner
        ? scheme.primaryContainer
        : scheme.surfaceContainerHighest;
    final l10n = AppLocalizations.of(context);

    // The help explanation is Arabic; the rest is the practice language.
    Widget text = Text(turn.text);
    if (isHelp && turn.speaker == 'coach') {
      text = Directionality(
        textDirection: TextDirection.rtl,
        child: SizedBox(width: double.infinity, child: text),
      );
    }

    return Align(
      alignment: isLearner ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 4),
        padding: const EdgeInsets.all(12),
        constraints: BoxConstraints(
          maxWidth: MediaQuery.sizeOf(context).width * 0.8,
        ),
        decoration: BoxDecoration(
          color: color,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            text,
            if (turn.phraseToTry != null) ...[
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  color: scheme.tertiary.withValues(alpha: 0.2),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  '${l10n.phraseToTry} : ${turn.phraseToTry}',
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
