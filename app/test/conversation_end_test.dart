import 'dart:convert';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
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
import 'package:speaking_coach/screens/feedback_screen.dart';

import 'conv_notifier_test.dart' show FakePlayer, FakeRecorder;

const _report = {
  'status': 'feedback_ready',
  'scores': null,
  'corrections': [
    {
      'mistake_id': 'm1',
      'original': 'Je veux',
      'corrected': 'Je voudrais un café',
      'reason': 'سبب',
      'category': 'grammar',
      'audio_url': null,
    },
  ],
  'new_words': <String>[],
};

http.Response _json(int status, Object body) => http.Response(
  jsonEncode(body),
  status,
  headers: {'content-type': 'application/json'},
);

void main() {
  late Directory dir;
  late List<String> calls; // "METHOD path"
  late bool endOffline;
  String? limitReason;

  setUp(() {
    dir = Directory.systemTemp.createTempSync('end');
    calls = [];
    endOffline = false;
    limitReason = null;
  });
  tearDown(() => dir.deleteSync(recursive: true));

  Widget app() {
    final clip = File('${dir.path}/c.m4a')..writeAsBytesSync([1, 2, 3]);
    final api = ApiClient(
      baseUrl: 'http://x',
      token: () async => 't',
      client: MockClient.streaming((req, body) async {
        await body.drain<void>();
        calls.add('${req.method} ${req.url.path}');
        Future<http.StreamedResponse> reply(int s, Object b) async {
          final r = _json(s, b);
          return http.StreamedResponse(
            Stream.value(r.bodyBytes),
            s,
            headers: r.headers,
          );
        }

        if (req.url.path.endsWith('/end')) {
          if (endOffline) throw const SocketException('offline');
          return reply(200, _report);
        }
        if (req.url.path.endsWith('/turns')) {
          return reply(409, {'error': 'session_limit', 'reason': limitReason});
        }
        return reply(200, _report); // GET /feedback
      }),
    );
    final start = SessionStart.fromJson({
      'session': {
        'id': 's1',
        'scenario_id': 'bank',
        'language': 'fr',
        'status': 'active',
        'started_at': '2026-01-01T00:00:00Z',
        'ended_at': null,
        'scores': null,
        'ai_cost_usd': 0,
      },
      'turns': <Object>[],
    });
    final router = GoRouter(
      initialLocation: '/session/s1',
      initialExtra: start,
      routes: [
        GoRoute(
          path: '/session/:id',
          builder: (_, s) => ConversationScreen(
            sessionId: s.pathParameters['id']!,
            start: s.extra is SessionStart ? s.extra as SessionStart : null,
          ),
          routes: [
            GoRoute(
              path: 'feedback',
              builder: (_, s) => FeedbackScreen(
                sessionId: s.pathParameters['id']!,
                initial: s.extra is FeedbackResult
                    ? s.extra as FeedbackResult
                    : null,
              ),
            ),
          ],
        ),
      ],
    );
    return ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        clipRecorderProvider.overrideWithValue(FakeRecorder(clip.path)),
        audioQueueProvider.overrideWithValue(FakePlayer()),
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

  testWidgets('a network error on /end lands on the feedback screen, which '
      'loads the report with GET', (tester) async {
    endOffline = true;
    await tester.pumpWidget(app());
    await tester.pumpAndSettle();
    await tester.tap(find.text('Terminer'));
    await tester.pumpAndSettle();
    expect(calls, ['POST /sessions/s1/end', 'GET /sessions/s1/feedback']);
    expect(find.text('Je voudrais un café'), findsOneWidget);
    expect(
      find.text(
        'Impossible de terminer la conversation. '
        'Vérifiez votre connexion.',
      ),
      findsNothing,
    );
  });

  for (final (reason, text) in [
    ('duration', 'Temps écoulé'),
    ('turns', 'Nombre maximum de tours atteint'),
    ('cost', 'Limite de la séance atteinte'),
  ]) {
    testWidgets('session_limit "$reason" tells the learner why', (
      tester,
    ) async {
      limitReason = reason;
      await tester.pumpWidget(app());
      await tester.pumpAndSettle();
      final mic = tester.getCenter(find.byKey(const Key('mic')));
      final g = await tester.startGesture(mic);
      await tester.pump(const Duration(seconds: 1));
      await g.up();
      // The upload reads the clip with real file I/O, which FakeAsync cannot drive.
      for (var i = 0; i < 5; i++) {
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 50)),
        );
        await tester.pump(const Duration(milliseconds: 50));
      }
      await tester.pumpAndSettle();
      expect(calls, contains('POST /sessions/s1/end'));
      expect(find.text('Je voudrais un café'), findsOneWidget);
      expect(find.text(text), findsOneWidget);
    });
  }
}
