import 'dart:convert';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:speaking_coach/api/api_client.dart';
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

  @override
  Future<bool> start() async => allowed;
  @override
  Future<RecordedClip?> stop() async => RecordedClip(path, duration);
  @override
  Future<void> dispose() async {}
}

class FakePlayer implements AudioQueue {
  final played = <List<String>>[];
  @override
  Future<void> play(List<String> urls) async => played.add(urls);
  @override
  Future<void> stop() async {}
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

  setUp(() {
    dir = Directory.systemTemp.createTempSync('conv');
    clip = File('${dir.path}/c.m4a')..writeAsBytesSync([1, 2, 3]);
    recorder = FakeRecorder(clip.path);
    player = FakePlayer();
    requests = [];
    bodies = [];
    failuresLeft = 1;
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
}
