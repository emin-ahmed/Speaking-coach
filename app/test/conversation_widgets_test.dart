import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:speaking_coach/api/models.dart';
import 'package:speaking_coach/l10n/app_localizations.dart';
import 'package:speaking_coach/widgets/turn_bubble.dart';

Widget wrap(Widget child) => MaterialApp(
  locale: const Locale('fr'),
  localizationsDelegates: const [
    AppLocalizations.delegate,
    ...GlobalMaterialLocalizations.delegates,
  ],
  supportedLocales: AppLocalizations.supportedLocales,
  home: Scaffold(body: child),
);

void main() {
  testWidgets('help bubble is RTL and highlights the phrase to try', (
    tester,
  ) async {
    const turn = Turn(
      id: 'h',
      idx: 3,
      speaker: 'coach',
      kind: 'help',
      text: 'شرح',
      phraseToTry: 'Je voudrais un café',
    );
    await tester.pumpWidget(wrap(const TurnBubble(turn: turn)));
    final dir = tester.widget<Directionality>(
      find
          .ancestor(of: find.text('شرح'), matching: find.byType(Directionality))
          .first,
    );
    expect(dir.textDirection, TextDirection.rtl);
    expect(find.textContaining('Je voudrais un café'), findsOneWidget);
  });
}
