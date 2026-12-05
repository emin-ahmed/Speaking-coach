import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:speaking_coach/api/api_client.dart';
import 'package:speaking_coach/audio/player.dart';
import 'package:speaking_coach/audio/recorder.dart';
import 'package:speaking_coach/auth/auth.dart';
import 'package:speaking_coach/conversation/conv_notifier.dart';
import 'package:speaking_coach/l10n/app_localizations.dart';
import 'package:speaking_coach/widgets/help_sheet.dart';

class _Recorder implements ClipRecorder {
  int starts = 0;
  int stops = 0;
  @override
  Future<bool> start() async {
    starts++;
    return true;
  }

  @override
  Future<RecordedClip?> stop() async {
    stops++;
    return null; // too short: discarded, nothing uploaded
  }

  @override
  Future<void> dispose() async {}
}

class _Player implements AudioQueue {
  @override
  Future<void> play(List<String> urls) async {}
  @override
  Future<void> stop() async {}
  @override
  Future<void> dispose() async {}
}

void main() {
  testWidgets('help sheet mic gets both press and release', (tester) async {
    final recorder = _Recorder();
    const args = ConvArgs('s1');
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          apiClientProvider.overrideWithValue(
            ApiClient(baseUrl: 'http://x', token: () async => 't'),
          ),
          clipRecorderProvider.overrideWithValue(recorder),
          audioQueueProvider.overrideWithValue(_Player()),
        ],
        child: MaterialApp(
          locale: const Locale('fr'),
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: [
            AppLocalizations.delegate,
            ...GlobalMaterialLocalizations.delegates,
          ],
          home: Builder(
            builder: (context) => Scaffold(
              body: TextButton(
                onPressed: () => showModalBottomSheet<void>(
                  context: context,
                  builder: (_) => const HelpSheet(args: args),
                ),
                child: const Text('open'),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();

    final gesture = await tester.startGesture(
      tester.getCenter(find.byKey(const Key('mic'))),
    );
    await tester.pump(const Duration(milliseconds: 600));
    await tester.pump();
    expect(recorder.starts, 1);
    // The mic shows the recording state while held.
    expect(find.byIcon(Icons.stop), findsOneWidget);

    await gesture.up();
    await tester.pumpAndSettle();
    expect(recorder.stops, 1);
    expect(find.byType(HelpSheet), findsNothing); // sheet closed
  });

  Widget sheetApp(http.Client client) => ProviderScope(
    overrides: [
      apiClientProvider.overrideWithValue(
        ApiClient(baseUrl: 'http://x', token: () async => 't', client: client),
      ),
      clipRecorderProvider.overrideWithValue(_Recorder()),
      audioQueueProvider.overrideWithValue(_Player()),
    ],
    child: MaterialApp(
      locale: const Locale('fr'),
      supportedLocales: AppLocalizations.supportedLocales,
      localizationsDelegates: [
        AppLocalizations.delegate,
        ...GlobalMaterialLocalizations.delegates,
      ],
      home: const Scaffold(body: HelpSheet(args: ConvArgs('s1'))),
    ),
  );

  testWidgets('typed help is capped at 500 characters', (tester) async {
    await tester.pumpWidget(
      sheetApp(MockClient((_) async => http.Response('{}', 200))),
    );
    await tester.enterText(find.byType(TextField), 'a' * 600);
    await tester.pump();
    final field = tester.widget<TextField>(find.byType(TextField));
    expect(field.maxLength, 500);
    expect(field.controller!.text.length, 500);
  });

  testWidgets('422 bad_request on help says the question is too long', (
    tester,
  ) async {
    await tester.pumpWidget(
      sheetApp(
        MockClient(
          (_) async => http.Response(
            '{"error":"bad_request"}',
            422,
            headers: {'content-type': 'application/json'},
          ),
        ),
      ),
    );
    await tester.enterText(find.byType(TextField), 'Comment dire ?');
    await tester.tap(find.text('Envoyer'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Question trop longue'), findsOneWidget);
  });
}
