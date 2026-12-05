import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:speaking_coach/api/models.dart';
import 'package:speaking_coach/home_providers.dart';
import 'package:speaking_coach/l10n/app_localizations.dart';
import 'package:speaking_coach/screens/home_screen.dart';

class FakeLanguage extends PracticeLanguage {
  @override
  String build() => 'fr';
}

Widget app(ReviewSummary summary, {List<Scenario> scenarios = const []}) =>
    ProviderScope(
      overrides: [
        practiceLanguageProvider.overrideWith(FakeLanguage.new),
        reviewSummaryProvider.overrideWith((ref, lang) async => summary),
        scenariosProvider.overrideWith((ref, lang) async => scenarios),
      ],
      child: MaterialApp(
        locale: Locale('fr'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: [
          AppLocalizations.delegate,
          ...GlobalMaterialLocalizations.delegates,
        ],
        home: const HomeScreen(),
      ),
    );

void main() {
  testWidgets('home shows review card with count and minutes', (tester) async {
    await tester.pumpWidget(app(const ReviewSummary(dueCount: 9, minutes: 3)));
    await tester.pumpAndSettle();
    expect(find.textContaining('9'), findsOneWidget);
    expect(find.textContaining('3 min'), findsOneWidget);
  });

  testWidgets('home hides review card when nothing is due', (tester) async {
    await tester.pumpWidget(app(const ReviewSummary(dueCount: 0, minutes: 0)));
    await tester.pumpAndSettle();
    expect(find.textContaining('Réviser'), findsNothing);
  });

  testWidgets('empty scenario list shows Bientôt disponible', (tester) async {
    await tester.pumpWidget(app(const ReviewSummary(dueCount: 0, minutes: 0)));
    await tester.pumpAndSettle();
    expect(find.text('Bientôt disponible'), findsOneWidget);
  });

  testWidgets('scenarios are listed', (tester) async {
    await tester.pumpWidget(
      app(
        const ReviewSummary(dueCount: 0, minutes: 0),
        scenarios: const [
          Scenario(
            id: 'bank',
            language: 'fr',
            title: 'À la banque',
            goal: 'Ouvrir un compte',
          ),
        ],
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('À la banque'), findsOneWidget);
  });
}
