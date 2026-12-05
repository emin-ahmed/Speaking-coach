import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'dart:async';
import 'dart:convert';

import 'package:go_router/go_router.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:speaking_coach/api/api_client.dart';
import 'package:speaking_coach/api/models.dart';
import 'package:speaking_coach/auth/auth.dart';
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

  testWidgets('double tap on a scenario sends exactly one POST /sessions', (
    tester,
  ) async {
    var posts = 0;
    final gate = Completer<http.Response>();
    final client = ApiClient(
      baseUrl: 'http://x',
      token: () async => 't',
      client: MockClient((req) {
        if (req.method == 'POST' && req.url.path == '/sessions') {
          posts++;
          return gate.future;
        }
        return Future.value(http.Response('{}', 200));
      }),
    );
    final router = GoRouter(
      routes: [
        GoRoute(path: '/', builder: (_, _) => const HomeScreen()),
        GoRoute(
          path: '/session/:id',
          builder: (_, state) => Text('session ${state.pathParameters['id']}'),
        ),
      ],
    );
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          practiceLanguageProvider.overrideWith(FakeLanguage.new),
          apiClientProvider.overrideWithValue(client),
          reviewSummaryProvider.overrideWith(
            (ref, lang) async => const ReviewSummary(dueCount: 0, minutes: 0),
          ),
          scenariosProvider.overrideWith(
            (ref, lang) async => const [
              Scenario(
                id: 'bank',
                language: 'fr',
                title: 'À la banque',
                goal: 'g',
              ),
            ],
          ),
        ],
        child: MaterialApp.router(
          locale: const Locale('fr'),
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: [
            AppLocalizations.delegate,
            ...GlobalMaterialLocalizations.delegates,
          ],
          routerConfig: router,
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('À la banque'));
    await tester.pump();
    await tester.tap(find.text('À la banque'));
    await tester.pump();
    expect(posts, 1);

    gate.complete(
      http.Response(
        jsonEncode({
          'session': {
            'id': 's1',
            'scenario_id': 'bank',
            'language': 'fr',
            'status': 'active',
            'started_at': '2026-12-04T10:00:00Z',
            'ended_at': null,
            'scores': null,
            'ai_cost_usd': 0,
          },
          'turns': [],
        }),
        200,
        headers: {'content-type': 'application/json'},
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('session s1'), findsOneWidget);
    expect(posts, 1);
  });
}
