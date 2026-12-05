import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:speaking_coach/api/api_client.dart';
import 'package:speaking_coach/api/models.dart';
import 'package:speaking_coach/audio/player.dart';
import 'package:speaking_coach/audio/recorder.dart';
import 'package:speaking_coach/auth/auth.dart';
import 'package:speaking_coach/home_providers.dart';
import 'package:speaking_coach/review/review_notifier.dart';
import 'package:speaking_coach/review/review_state.dart';

import 'conv_notifier_test.dart' show FakePlayer, FakeRecorder;

class _Fr extends PracticeLanguage {
  @override
  String build() => 'fr';
}

Map<String, dynamic> mistake(String id) => {
  'id': id,
  'original': null,
  'corrected': 'phrase $id',
  'explanation': 'شرح',
  'category': 'grammar',
  'source': 'feedback',
  'status': 'to_review',
  'due_at': null,
  'audio_url': 'http://a/$id.mp3',
  'session_id': null,
};

void main() {
  late Directory dir;
  late File clip;
  late FakeRecorder recorder;
  late FakePlayer player;
  late List<http.BaseRequest> requests;
  late List<String> bodies;
  late List<_Reply> replies; // consumed per review upload
  late int summaryBuilds;

  setUp(() {
    dir = Directory.systemTemp.createTempSync('rev');
    clip = File('${dir.path}/c.m4a')..writeAsBytesSync([1, 2, 3]);
    recorder = FakeRecorder(clip.path);
    player = FakePlayer();
    requests = [];
    bodies = [];
    replies = [];
    summaryBuilds = 0;
  });
  tearDown(() => dir.deleteSync(recursive: true));

  ProviderContainer makeContainer() {
    final api = ApiClient(
      baseUrl: 'http://x',
      token: () async => 't',
      client: MockClient.streaming((req, body) async {
        requests.add(req);
        bodies.add(
          utf8.decode(
            await body.expand((b) => b).toList(),
            allowMalformed: true,
          ),
        );
        http.StreamedResponse json(int code, Object o) => http.StreamedResponse(
          Stream.value(utf8.encode(jsonEncode(o))),
          code,
          headers: {'content-type': 'application/json'},
        );
        if (req.method == 'GET') {
          return json(200, {
            'items': [mistake('a'), mistake('b')],
          });
        }
        final r = replies.removeAt(0);
        if (r.offline) throw const SocketException('offline');
        return json(r.status, r.body);
      }),
    );
    final c = ProviderContainer(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        clipRecorderProvider.overrideWithValue(recorder),
        audioQueueProvider.overrideWithValue(player),
        practiceLanguageProvider.overrideWith(_Fr.new),
        reviewSummaryProvider.overrideWith((ref, lang) async {
          summaryBuilds++;
          return const ReviewSummary(dueCount: 0, minutes: 0);
        }),
      ],
    );
    addTearDown(c.dispose);
    return c;
  }

  Future<void> settle() async {
    for (var i = 0; i < 5; i++) {
      await Future<void>.delayed(Duration.zero);
    }
  }

  Future<void> speak(ReviewNotifier n) async {
    await n.startRecording();
    await n.stopRecording();
  }

  test('loads due items for the language and plays the model audio', () async {
    final c = makeContainer();
    final sub = c.listen(reviewProvider, (_, _) {});
    await settle();
    expect(requests.single.url.toString(), 'http://x/reviews/due?language=fr');
    expect(sub.read().phase, ReviewPhase.ready);
    expect(player.played.last, ['http://a/a.mp3']);
  });

  test('network error then retry resends the same clip', () async {
    replies = [
      _Reply.offline(),
      _Reply(200, {'said': 'phrase a', 'correct': true, 'status': 'to_review'}),
    ];
    final c = makeContainer();
    final sub = c.listen(reviewProvider, (_, _) {});
    await settle();
    final n = c.read(reviewProvider.notifier);

    await speak(n);
    expect(sub.read().phase, ReviewPhase.retry);
    expect(clip.existsSync(), isTrue);

    await n.retry();
    final uploads = requests.where((r) => r.method == 'POST').toList();
    expect(uploads.length, 2);
    expect(uploads.every((r) => r.url.path == '/mistakes/a/review'), isTrue);
    String payload(String b) =>
        RegExp(r'\r\n\r\n(.*)\r\n--', dotAll: true).firstMatch(b)!.group(1)!;
    expect(payload(bodies[1]), payload(bodies[2])); // same clip bytes
    expect(payload(bodies[1]), '\x01\x02\x03');
    expect(bodies[1], contains('name="audio"'));
    expect(sub.read().phase, ReviewPhase.result);
    expect(sub.read().result!.said, 'phrase a');
    expect(clip.existsSync(), isFalse);
  });

  test('already_mastered skips the item and plays the next one', () async {
    replies = [
      _Reply(409, {'error': 'already_mastered'}),
    ];
    final c = makeContainer();
    final sub = c.listen(reviewProvider, (_, _) {});
    await settle();
    await speak(c.read(reviewProvider.notifier));
    await settle();
    expect(sub.read().phase, ReviewPhase.ready);
    expect(sub.read().current!.id, 'b');
    expect(player.played.last, ['http://a/b.mp3']);
    expect(clip.existsSync(), isFalse);
  });

  test('finishing refreshes the home summary', () async {
    replies = [
      _Reply(200, {'said': 'a', 'correct': true, 'status': 'mastered'}),
      _Reply(200, {'said': 'b', 'correct': false, 'status': 'to_review'}),
    ];
    final c = makeContainer();
    final sub = c.listen(reviewProvider, (_, _) {});
    final summary = c.listen(reviewSummaryProvider('fr'), (_, _) {});
    await settle();
    final n = c.read(reviewProvider.notifier);
    expect(summaryBuilds, 1);
    await speak(n);
    n.next();
    clip.writeAsBytesSync([1]); // recorder returns the same path again
    await speak(n);
    n.next();
    await settle();
    expect(sub.read().phase, ReviewPhase.done);
    expect(sub.read().correct, 1);
    expect(sub.read().incorrect, 1);
    expect(summaryBuilds, 2);
    summary.close();
  });

  test('leaving while start() is in flight stops the recorder', () async {
    recorder.startGate = Completer<void>();
    final c = makeContainer();
    final sub = c.listen(reviewProvider, (_, _) {});
    await settle();
    final starting = c.read(reviewProvider.notifier).startRecording();
    await settle();
    sub.close();
    await settle();
    recorder.startGate!.complete();
    await starting;
    await settle();
    expect(recorder.stops, 1);
    expect(clip.existsSync(), isFalse);
  });

  test('leaving with a clip waiting for retry deletes it', () async {
    replies = [_Reply.offline()];
    final c = makeContainer();
    final sub = c.listen(reviewProvider, (_, _) {});
    await settle();
    await speak(c.read(reviewProvider.notifier));
    expect(clip.existsSync(), isTrue);
    sub.close();
    await settle();
    expect(clip.existsSync(), isFalse);
  });
}

class _Reply {
  _Reply(this.status, this.body) : offline = false;
  _Reply.offline() : status = 0, body = const {}, offline = true;
  final int status;
  final Map<String, dynamic> body;
  final bool offline;
}
