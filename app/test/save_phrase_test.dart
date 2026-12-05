import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:speaking_coach/api/api_client.dart';
import 'package:speaking_coach/api/models.dart';
import 'package:speaking_coach/audio/player.dart';
import 'package:speaking_coach/audio/recorder.dart';
import 'package:speaking_coach/auth/auth.dart';
import 'package:speaking_coach/l10n/app_localizations.dart';
import 'package:speaking_coach/screens/conversation_screen.dart';

import 'conv_notifier_test.dart' show FakePlayer, FakeRecorder;

Turn turn(
  String id,
  int idx,
  String speaker,
  String text, {
  String kind = 'practice',
  String? phrase,
}) => Turn(
  id: id,
  idx: idx,
  speaker: speaker,
  kind: kind,
  text: text,
  phraseToTry: phrase,
);

void main() {
  late List<http.Request> posts;
  late int status;
  late String body;

  setUp(() {
    posts = [];
    status = 201;
    body = '{}';
  });

  Widget app(List<Turn> turns) {
    final api = ApiClient(
      baseUrl: 'http://x',
      token: () async => 't',
      client: MockClient((req) async {
        posts.add(req);
        return http.Response(
          body,
          status,
          headers: {'content-type': 'application/json; charset=utf-8'},
        );
      }),
    );
    return ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        clipRecorderProvider.overrideWithValue(FakeRecorder('/none')),
        audioQueueProvider.overrideWithValue(FakePlayer()),
      ],
      child: MaterialApp(
        locale: const Locale('fr'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: const [
          AppLocalizations.delegate,
          ...GlobalMaterialLocalizations.delegates,
        ],
        home: ConversationScreen(
          sessionId: 's1',
          start: SessionStart(
            PracticeSession(
              id: 's1',
              scenarioId: 'bank',
              language: 'fr',
              status: 'active',
              startedAt: DateTime(2026),
            ),
            turns,
          ),
        ),
      ),
    );
  }

  final turns = [
    turn('c1', 0, 'coach', 'Bonjour, que désirez-vous ?'),
    turn('l1', 1, 'learner', 'Je veux un compte'),
    turn('q1', 2, 'learner', 'شنو نقول', kind: 'help'),
    turn(
      'h1',
      3,
      'coach',
      'اشرح',
      kind: 'help',
      phrase: 'Je voudrais ouvrir un compte',
    ),
    turn(
      'hint-0',
      -1,
      'coach',
      'تلميح',
      kind: 'help',
      phrase: 'Un compte, svp',
    ),
  ];

  // Leaving the screen stops the fake player, which uses a zero-length timer.
  Future<void> leave(WidgetTester tester) async {
    await tester.pumpWidget(const SizedBox());
    await tester.pump(const Duration(milliseconds: 1));
  }

  Future<void> longPress(WidgetTester tester, String text) async {
    await tester.longPress(find.text(text));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 100));
  }

  testWidgets('long-press on a learner bubble saves its text', (tester) async {
    await tester.pumpWidget(app(turns));
    await tester.pump();
    await longPress(tester, 'Je veux un compte');
    final j = jsonDecode(posts.single.body) as Map<String, dynamic>;
    expect(posts.single.url.path, '/mistakes');
    expect(j, {'turn_id': 'l1', 'text': 'Je veux un compte'});
    expect(find.text('Enregistré dans le carnet'), findsOneWidget);
    await leave(tester);
  });

  testWidgets('long-press on a coach practice bubble saves its text', (
    tester,
  ) async {
    await tester.pumpWidget(app(turns));
    await tester.pump();
    await longPress(tester, 'Bonjour, que désirez-vous ?');
    expect(jsonDecode(posts.single.body), {
      'turn_id': 'c1',
      'text': 'Bonjour, que désirez-vous ?',
    });
    await leave(tester);
  });

  testWidgets('a help answer saves its phrase to try', (tester) async {
    status = 200; // already saved still counts as success
    await tester.pumpWidget(app(turns));
    await tester.pump();
    await longPress(tester, 'اشرح');
    expect(jsonDecode(posts.single.body), {
      'turn_id': 'h1',
      'text': 'Je voudrais ouvrir un compte',
    });
    expect(find.text('Enregistré dans le carnet'), findsOneWidget);
    await leave(tester);
  });

  testWidgets('help question and local hint bubbles cannot be saved', (
    tester,
  ) async {
    await tester.pumpWidget(app(turns));
    await tester.pump();
    await longPress(tester, 'شنو نقول');
    await longPress(tester, 'تلميح');
    expect(posts, isEmpty);
    await leave(tester);
  });

  testWidgets('a too-long phrase shows the too-long message', (tester) async {
    status = 422;
    body = '{"error":"bad_request"}';
    await tester.pumpWidget(app(turns));
    await tester.pump();
    await longPress(tester, 'Je veux un compte');
    expect(find.text('Phrase trop longue pour le carnet.'), findsOneWidget);
    await leave(tester);
  });

  testWidgets('other errors show the generic message', (tester) async {
    status = 500;
    await tester.pumpWidget(app(turns));
    await tester.pump();
    await longPress(tester, 'Je veux un compte');
    expect(find.text("Impossible d'enregistrer la phrase."), findsOneWidget);
    await leave(tester);
  });
}
