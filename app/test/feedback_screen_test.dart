import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:speaking_coach/api/api_client.dart';
import 'package:speaking_coach/api/models.dart';
import 'package:speaking_coach/audio/player.dart';
import 'package:speaking_coach/auth/auth.dart';
import 'package:speaking_coach/l10n/app_localizations.dart';
import 'package:speaking_coach/screens/feedback_screen.dart';

import 'conv_notifier_test.dart' show FakePlayer;

Map<String, dynamic> fb(
  String status, {
  Map<String, dynamic>? scores,
  List<Map<String, dynamic>> corrections = const [],
  List<String> newWords = const [],
}) => {
  'status': status,
  'scores': scores,
  'corrections': corrections,
  'new_words': newWords,
};

Map<String, dynamic> corr({String? original, String? audio}) => {
  'mistake_id': 'm1',
  'original': original,
  'corrected': 'Je voudrais un café',
  'reason': 'سبب',
  'category': 'grammar',
  'audio_url': audio,
};

void main() {
  late List<http.BaseRequest> requests;
  late List<Map<String, dynamic>> getReplies;
  late Map<String, dynamic> postReply;
  late FakePlayer player;
  String? postError;

  setUp(() {
    postError = null;
    requests = [];
    getReplies = [];
    postReply = fb('feedback_ready');
    player = FakePlayer();
  });

  Widget app(
    FeedbackResult? initial, {
    String? scenario,
    Widget Function(Widget)? wrap,
  }) {
    final api = ApiClient(
      baseUrl: 'http://x',
      token: () async => 't',
      client: MockClient((req) async {
        requests.add(req);
        Map<String, dynamic> body;
        if (req.url.path == '/sessions') {
          body = {
            'session': {
              'id': 'new1',
              'scenario_id': 'bank',
              'language': 'fr',
              'status': 'active',
              'started_at': '2026-01-01T00:00:00Z',
              'ended_at': null,
              'scores': null,
              'ai_cost_usd': 0,
            },
            'turns': [],
          };
        } else if (req.method == 'POST' && postError != null) {
          return http.Response(
            jsonEncode({'error': postError}),
            409,
            headers: {'content-type': 'application/json'},
          );
        } else if (req.method == 'POST') {
          body = postReply;
        } else {
          body = getReplies.length > 1 ? getReplies.removeAt(0) : getReplies[0];
        }
        return http.Response(
          jsonEncode(body),
          200,
          headers: {'content-type': 'application/json; charset=utf-8'},
        );
      }),
    );
    final router = GoRouter(
      routes: [
        GoRoute(
          path: '/',
          builder: (_, _) => FeedbackScreen(
            sessionId: 's1',
            initial: initial,
            scenarioId: scenario,
          ),
        ),
        GoRoute(
          path: '/session/:id',
          builder: (_, s) => Text('session ${s.pathParameters['id']}'),
        ),
      ],
    );
    return ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        audioQueueProvider.overrideWithValue(player),
      ],
      child: MaterialApp.router(
        locale: const Locale('fr'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: const [
          AppLocalizations.delegate,
          ...GlobalMaterialLocalizations.delegates,
        ],
        routerConfig: router,
      ),
    );
  }

  FeedbackResult result(Map<String, dynamic> j) => FeedbackResult.fromJson(j);

  testWidgets('feedback hides null pronunciation score', (tester) async {
    await tester.pumpWidget(
      app(
        result(
          fb(
            'feedback_ready',
            scores: {'fluency': 72, 'pronunciation': null, 'new_words': 2},
            newWords: ['guichet', 'virement'],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Fluidité'), findsOneWidget);
    expect(find.text('72/100'), findsOneWidget);
    expect(find.text('Prononciation'), findsNothing);
    expect(find.text('guichet'), findsOneWidget);
    expect(find.text('virement'), findsOneWidget);
  });

  testWidgets('feedback shows retry on feedback_failed and regenerates', (
    tester,
  ) async {
    postReply = fb('feedback_ready', corrections: [corr(original: 'Je veux')]);
    await tester.pumpWidget(app(result(fb('feedback_failed'))));
    await tester.pumpAndSettle();
    expect(find.text('Réessayer'), findsOneWidget);
    await tester.tap(find.text('Réessayer'));
    await tester.pumpAndSettle();
    final post = requests.singleWhere((r) => r.method == 'POST');
    expect(post.url.path, '/sessions/s1/feedback');
    expect(find.text('Je voudrais un café'), findsOneWidget);
    expect(find.text('Réessayer'), findsNothing);
  });

  testWidgets('409 feedback_not_retryable reloads the result with GET', (
    tester,
  ) async {
    // The first "Réessayer" timed out client-side but the server succeeded.
    postError = 'feedback_not_retryable';
    getReplies = [
      fb('feedback_ready', corrections: [corr(original: 'Je veux')]),
    ];
    await tester.pumpWidget(app(result(fb('feedback_failed'))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Réessayer'));
    await tester.pumpAndSettle();
    expect(requests.map((r) => '${r.method} ${r.url.path}'), [
      'POST /sessions/s1/feedback',
      'GET /sessions/s1/feedback',
    ]);
    expect(find.text('Je voudrais un café'), findsOneWidget);
    expect(find.text('Réessayer'), findsNothing);
    expect(
      find.text(
        AppLocalizations.of(tester.element(find.byType(Scaffold).first))
            .errorGeneric,
      ),
      findsNothing,
    );
  });

  testWidgets('polling stops once the feedback is ready', (tester) async {
    getReplies = [
      fb('ended'),
      fb('feedback_ready', corrections: [corr()]),
    ];
    await tester.pumpWidget(app(result(fb('ended'))));
    await tester.pump();
    expect(requests, isEmpty); // the initial result is not fetched again
    await tester.pump(const Duration(seconds: 2));
    await tester.pump(const Duration(seconds: 2));
    await tester.pump();
    expect(find.text('Je voudrais un café'), findsOneWidget);
    expect(requests.length, 2);
    await tester.pump(const Duration(seconds: 20));
    expect(requests.length, 2);
  });

  testWidgets('still ended after 30 s shows the refresh message', (
    tester,
  ) async {
    getReplies = [fb('ended')];
    await tester.pumpWidget(app(result(fb('ended'))));
    for (var i = 0; i < 15; i++) {
      await tester.pump(const Duration(seconds: 2));
    }
    await tester.pump();
    expect(find.textContaining('encore en préparation'), findsOneWidget);
    final polls = requests.length;
    expect(polls, 15);
    await tester.pump(const Duration(seconds: 10));
    expect(requests.length, polls);

    getReplies = [
      fb('feedback_ready', corrections: [corr()]),
    ];
    await tester.tap(find.text('Actualiser'));
    await tester.pumpAndSettle();
    expect(find.text('Je voudrais un café'), findsOneWidget);
  });

  testWidgets('without an initial result it loads with GET', (tester) async {
    getReplies = [
      fb('feedback_ready', corrections: [corr()]),
    ];
    await tester.pumpWidget(app(null));
    await tester.pumpAndSettle();
    expect(requests.single.method, 'GET');
    expect(requests.single.url.path, '/sessions/s1/feedback');
    expect(find.text('Je voudrais un café'), findsOneWidget);
  });

  testWidgets('correction rows: crossed original, rtl reason, play', (
    tester,
  ) async {
    await tester.pumpWidget(
      app(
        result(
          fb(
            'feedback_ready',
            corrections: [
              corr(original: 'Je veux un café', audio: 'http://a/1.mp3'),
              {...corr(), 'mistake_id': 'm2', 'corrected': 'Autre phrase'},
            ],
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    final original = tester.widget<Text>(find.text('Je veux un café'));
    expect(original.style!.decoration, TextDecoration.lineThrough);
    final dir = tester.widget<Directionality>(
      find
          .ancestor(
            of: find.text('سبب').first,
            matching: find.byType(Directionality),
          )
          .first,
    );
    expect(dir.textDirection, TextDirection.rtl);
    // One play button only: the second correction has no audio.
    expect(find.byIcon(Icons.volume_up), findsOneWidget);
    await tester.tap(find.byIcon(Icons.volume_up));
    await tester.pump(const Duration(milliseconds: 1));
    expect(player.played.last, ['http://a/1.mp3']);
    // Leaving the screen stops the playback.
    final stops = player.stops;
    await tester.pumpWidget(const SizedBox());
    await tester.pump(const Duration(milliseconds: 1));
    expect(player.stops, stops + 1);
  });

  testWidgets('practice again starts a session for the same scenario', (
    tester,
  ) async {
    await tester.pumpWidget(
      app(result(fb('feedback_ready')), scenario: 'bank'),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Pratiquer encore'));
    await tester.pumpAndSettle();
    final post = requests.singleWhere((r) => r.url.path == '/sessions');
    expect((post as http.Request).body, contains('"scenario_id":"bank"'));
    expect(find.text('session new1'), findsOneWidget);
  });

  testWidgets('practice again is hidden without a scenario', (tester) async {
    await tester.pumpWidget(app(result(fb('feedback_ready'))));
    await tester.pumpAndSettle();
    expect(find.text('Pratiquer encore'), findsNothing);
    expect(find.text("Retour à l'accueil"), findsOneWidget);
  });
}
