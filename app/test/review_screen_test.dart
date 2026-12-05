import 'dart:convert';
import 'dart:io';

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
import 'package:speaking_coach/home_providers.dart';
import 'package:speaking_coach/l10n/app_localizations.dart';
import 'package:speaking_coach/screens/review_screen.dart';

import 'conv_notifier_test.dart' show FakePlayer, FakeRecorder;

class _Fr extends PracticeLanguage {
  @override
  String build() => 'fr';
}

Map<String, dynamic> mistake(String id) => {
  'id': id,
  'original': null,
  'corrected': 'phrase $id',
  'explanation': 'شرح $id',
  'category': 'grammar',
  'source': 'feedback',
  'status': 'to_review',
  'due_at': null,
  'audio_url': 'http://a/$id.mp3',
  'session_id': null,
};

// Leaving the screen stops the fake player, which uses a zero-length timer.
Future<void> leave(WidgetTester tester) async {
  await tester.pumpWidget(const SizedBox());
  await tester.pump(const Duration(milliseconds: 1));
}

void main() {
  late Directory dir;
  late File clip;

  setUp(() {
    dir = Directory.systemTemp.createTempSync('revscr');
    clip = File('${dir.path}/c.m4a')..writeAsBytesSync([1]);
  });
  tearDown(() => dir.deleteSync(recursive: true));

  Widget app(List<Map<String, dynamic>> items, {bool correct = false}) {
    final api = ApiClient(
      baseUrl: 'http://x',
      token: () async => 't',
      client: MockClient((req) async {
        final body = req.method == 'GET'
            ? {'items': items}
            : {'said': 'je dit', 'correct': correct, 'status': 'to_review'};
        return http.Response(
          jsonEncode(body),
          200,
          headers: {'content-type': 'application/json; charset=utf-8'},
        );
      }),
    );
    return ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        clipRecorderProvider.overrideWithValue(FakeRecorder(clip.path)),
        audioQueueProvider.overrideWithValue(FakePlayer()),
        practiceLanguageProvider.overrideWith(_Fr.new),
        reviewSummaryProvider.overrideWith(
          (ref, l) async => const ReviewSummary(dueCount: 0, minutes: 0),
        ),
      ],
      child: const MaterialApp(
        locale: Locale('fr'),
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: [
          AppLocalizations.delegate,
          ...GlobalMaterialLocalizations.delegates,
        ],
        home: ReviewScreen(),
      ),
    );
  }

  testWidgets('empty list shows Rien à réviser', (tester) async {
    await tester.pumpWidget(app([]));
    await tester.pumpAndSettle();
    expect(find.text('Rien à réviser'), findsOneWidget);
    await leave(tester);
  });

  testWidgets('one item: speak, see what was heard, then the summary', (
    tester,
  ) async {
    await tester.pumpWidget(app([mistake('a')]));
    await tester.pumpAndSettle();
    expect(find.text('phrase a'), findsOneWidget);
    expect(find.text('شرح a'), findsOneWidget);
    expect(find.text('1 / 1'), findsOneWidget);

    final g = await tester.startGesture(
      tester.getCenter(find.byKey(const Key('mic'))),
    );
    await tester.pump(const Duration(seconds: 1));
    await g.up();
    // The multipart upload reads the clip with real file IO, and the spinner
    // keeps animating, so pump by hand instead of pumpAndSettle.
    for (var i = 0; i < 10 && find.text('Suivant').evaluate().isEmpty; i++) {
      await tester.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 50)),
      );
      await tester.pump();
    }
    expect(find.text('Pas tout à fait.'), findsOneWidget);
    expect(find.text('J\'ai entendu : je dit'), findsOneWidget);

    await tester.tap(find.text('Suivant'));
    await tester.pumpAndSettle();
    expect(find.text('Révision terminée'), findsOneWidget);
    expect(find.text('Correctes : 0 · À retravailler : 1'), findsOneWidget);
    await leave(tester);
  });
}
