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
import 'package:speaking_coach/conversation/conv_notifier.dart';
import 'package:speaking_coach/conversation/conv_state.dart';

class FakeRecorder implements ClipRecorder {
  FakeRecorder(this.path, {this.duration = const Duration(seconds: 2)});
  final String path;
  Duration duration;
  bool allowed = true;
  int stops = 0;
  // When set, start()/stop() wait for it (simulates a slow platform call).
  Completer<void>? startGate;
  Completer<void>? stopGate;

  @override
  Future<bool> start() async {
    await startGate?.future;
    return allowed;
  }

  @override
  Future<RecordedClip?> stop() async {
    stops++;
    await stopGate?.future;
    return RecordedClip(path, duration);
  }

  @override
  Future<void> dispose() async {}
}

class FakePlayer implements AudioQueue {
  final played = <List<String>>[];
  int stops = 0;
  // When true, play() stays pending until stop() (like real playback).
  bool hold = false;
  final _open = <Completer<void>>[];

  @override
  Future<void> play(List<String> urls) async {
    played.add(urls);
    if (!hold) return;
    final c = Completer<void>();
    _open.add(c);
    await c.future;
  }

  @override
  Future<void> stop() async {
    stops++;
    final done = [..._open];
    _open.clear();
    // The real player completes play() a little after stop() returns.
    Timer(Duration.zero, () {
      for (final c in done) {
        if (!c.isCompleted) c.complete();
      }
    });
  }

  @override
  Future<void> dispose() async {}
}

Map<String, dynamic> turnJson(int idx, String speaker, {String? audio}) => {
  'id': 'id$idx',
  'idx': idx,
  'speaker': speaker,
  'kind': 'practice',
  'text': 't$idx',
  'audio_url': audio,
};

void main() {
  late Directory dir;
  late File clip;
  late FakeRecorder recorder;
  late FakePlayer player;
  late List<http.BaseRequest> requests;
  late List<String> bodies;
  late int failuresLeft;
  String? errorCode;

  setUp(() {
    dir = Directory.systemTemp.createTempSync('conv');
    clip = File('${dir.path}/c.m4a')..writeAsBytesSync([1, 2, 3]);
    recorder = FakeRecorder(clip.path);
    player = FakePlayer();
    requests = [];
    bodies = [];
    failuresLeft = 1;
    errorCode = null;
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
        if (req.url.path.endsWith('/repeat')) {
          return http.StreamedResponse(
            Stream.value(utf8.encode('{"audio_url":"http://a/slow.mp3"}')),
            200,
            headers: {'content-type': 'application/json'},
          );
        }
        if (errorCode != null) {
          return http.StreamedResponse(
            Stream.value(utf8.encode('{"error":"$errorCode"}')),
            422,
            headers: {'content-type': 'application/json'},
          );
        }
        if (failuresLeft-- > 0) throw const SocketException('offline');
        final res = jsonEncode({
          'learner': turnJson(1, 'learner'),
          'coach': turnJson(2, 'coach', audio: 'http://a/2.mp3'),
          'scenario_complete': false,
        });
        return http.StreamedResponse(
          Stream.value(utf8.encode(res)),
          200,
          headers: {'content-type': 'application/json'},
        );
      }),
    );
    final c = ProviderContainer(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        clipRecorderProvider.overrideWithValue(recorder),
        audioQueueProvider.overrideWithValue(player),
      ],
    );
    addTearDown(c.dispose);
    return c;
  }

  String turnId(String body) =>
      RegExp(r'name="client_turn_id"\r\n\r\n([^\r]+)')
          .firstMatch(body)!
          .group(1)!;

  test(
    'network error then retry resends the same clip once, no duplicates',
    () async {
      final c = makeContainer();
      const args = ConvArgs('s1');
      final n = c.listen(convProvider(args), (_, _) {});
      final notifier = c.read(convProvider(args).notifier);

      await notifier.startRecording();
      expect(n.read().phase, Phase.recording);
      await notifier.stopRecording();
      expect(n.read().phase, Phase.retry);
      expect(n.read().message, ConvMessage.weakConnection);
      expect(n.read().turns, isEmpty);
      expect(clip.existsSync(), isTrue);

      await notifier.retry();
      expect(requests.length, 2);
      expect(requests.every((r) => r.url.path == '/sessions/s1/turns'), isTrue);
      expect(turnId(bodies[0]), turnId(bodies[1]));
      expect(n.read().turns.map((t) => t.idx), [1, 2]);
      expect(n.read().phase, Phase.idle);
      expect(player.played.single, ['http://a/2.mp3']);
      expect(clip.existsSync(), isFalse);
    },
  );

  test('Terminer in the retry phase deletes the pending clip', () async {
    final c = makeContainer();
    const args = ConvArgs('s1');
    final n = c.listen(convProvider(args), (_, _) {});
    final notifier = c.read(convProvider(args).notifier);
    await notifier.startRecording();
    await notifier.stopRecording();
    expect(n.read().phase, Phase.retry);
    expect(clip.existsSync(), isTrue);
    await notifier.finish();
    expect(n.read().phase, Phase.ended);
    expect(clip.existsSync(), isFalse);
  });

  test(
    'leaving the screen in the retry phase deletes the pending clip',
    () async {
      final c = makeContainer();
      const args = ConvArgs('s1');
      final sub = c.listen(convProvider(args), (_, _) {});
      final notifier = c.read(convProvider(args).notifier);
      await notifier.startRecording();
      await notifier.stopRecording();
      expect(sub.read().phase, Phase.retry);
      expect(clip.existsSync(), isTrue);
      sub.close(); // autoDispose: the screen is gone
      await Future<void>.delayed(Duration.zero);
      expect(clip.existsSync(), isFalse);
    },
  );

  test('clips under half a second are discarded without upload', () async {
    recorder.duration = const Duration(milliseconds: 300);
    final c = makeContainer();
    const args = ConvArgs('s1');
    final n = c.listen(convProvider(args), (_, _) {});
    final notifier = c.read(convProvider(args).notifier);
    await notifier.startRecording();
    await notifier.stopRecording();
    expect(n.read().phase, Phase.idle);
    expect(requests, isEmpty);
    expect(clip.existsSync(), isFalse);
  });

  test('mic permission denied shows the message', () async {
    recorder.allowed = false;
    final c = makeContainer();
    const args = ConvArgs('s1');
    final n = c.listen(convProvider(args), (_, _) {});
    await c.read(convProvider(args).notifier).startRecording();
    expect(n.read().phase, Phase.idle);
    expect(n.read().message, ConvMessage.micPermission);
  });

  test('repeat during playback does not end playback early', () async {
    player.hold = true;
    final c = makeContainer();
    final args = ConvArgs('s1', [
      Turn(
        id: 'o',
        idx: 0,
        speaker: 'coach',
        kind: 'coach',
        text: 'Bonjour',
        audioUrl: 'http://a/0.mp3',
      ),
    ]);
    final n = c.listen(convProvider(args), (_, _) {});
    await Future<void>.delayed(Duration.zero);
    expect(n.read().phase, Phase.playing);

    final repeating = c.read(convProvider(args).notifier).repeat();
    await Future<void>.delayed(const Duration(milliseconds: 50));
    // The first playback was stopped; only the repeat is still playing.
    expect(player.played.last, ['http://a/slow.mp3']);
    expect(n.read().phase, Phase.playing);
    player
      .._open.forEach((c) => c.complete())
      .._open.clear();
    await repeating;
  });

  test('leaving the screen stops recording and uploads nothing', () async {
    final c = makeContainer();
    const args = ConvArgs('s1');
    final n = c.listen(convProvider(args), (_, _) {});
    await c.read(convProvider(args).notifier).startRecording();
    expect(n.read().phase, Phase.recording);
    n.close();
    await Future<void>.delayed(Duration.zero);
    await Future<void>.delayed(Duration.zero);
    expect(recorder.stops, 1);
    expect(player.stops, 1);
    expect(requests, isEmpty);
    expect(clip.existsSync(), isFalse);
  });

  test('leaving while start() is in flight stops the recorder', () async {
    recorder.startGate = Completer<void>();
    final c = makeContainer();
    const args = ConvArgs('s1');
    final n = c.listen(convProvider(args), (_, _) {});
    final starting = c.read(convProvider(args).notifier).startRecording();
    await Future<void>.delayed(Duration.zero);
    n.close();
    await Future<void>.delayed(Duration.zero);
    recorder.startGate!.complete();
    await starting;
    await Future<void>.delayed(Duration.zero);
    expect(recorder.stops, 1);
    expect(clip.existsSync(), isFalse);
    expect(requests, isEmpty);
  });

  test('leaving while stop() is in flight deletes the clip', () async {
    final c = makeContainer();
    const args = ConvArgs('s1');
    final n = c.listen(convProvider(args), (_, _) {});
    final notifier = c.read(convProvider(args).notifier);
    await notifier.startRecording();
    recorder.stopGate = Completer<void>();
    final stopping = notifier.stopRecording();
    await Future<void>.delayed(Duration.zero);
    n.close();
    await Future<void>.delayed(Duration.zero);
    recorder.stopGate!.complete();
    await stopping;
    await Future<void>.delayed(Duration.zero);
    expect(clip.existsSync(), isFalse);
    expect(requests, isEmpty);
  });

  test('a failed upload that cannot be retried deletes the clip', () async {
    errorCode = 'no_speech';
    final c = makeContainer();
    const args = ConvArgs('s1');
    final n = c.listen(convProvider(args), (_, _) {});
    final notifier = c.read(convProvider(args).notifier);
    await notifier.startRecording();
    await notifier.stopRecording();
    expect(n.read().message, ConvMessage.noSpeech);
    expect(clip.existsSync(), isFalse);
  });

  test('release overlapping the auto-stop stops the recorder once', () async {
    final c = makeContainer();
    const args = ConvArgs('s1');
    c.listen(convProvider(args), (_, _) {});
    final notifier = c.read(convProvider(args).notifier);
    await notifier.startRecording();
    await Future.wait([notifier.stopRecording(), notifier.stopRecording()]);
    expect(recorder.stops, 1);
  });
}
