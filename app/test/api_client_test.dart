import 'dart:async';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:speaking_coach/api/api_client.dart';

ApiClient clientFor(
  MockClientHandler handler, {
  Duration timeout = const Duration(seconds: 25),
}) => ApiClient(
  baseUrl: 'http://x',
  token: () async => 't',
  client: MockClient(handler),
  timeout: timeout,
);

http.Response json(int status, String body) =>
    http.Response(body, status, headers: {'content-type': 'application/json'});

Matcher apiError(int status, String code, [String? reason]) => isA<ApiError>()
    .having((e) => e.status, 'status', status)
    .having((e) => e.code, 'code', code)
    .having((e) => e.reason, 'reason', reason);

void main() {
  test('ApiClient maps error body to ApiError', () async {
    final c = clientFor(
      (_) async => json(409, '{"error":"session_limit","reason":"cost"}'),
    );
    await expectLater(
      c.post('/sessions/1/turns'),
      throwsA(apiError(409, 'session_limit', 'cost')),
    );
  });

  test('401 with FastAPI detail body becomes unauthorized', () async {
    final c = clientFor((_) async => json(401, '{"detail":"unknown user"}'));
    await expectLater(c.get('/me'), throwsA(apiError(401, 'unauthorized')));
  });

  test('other non-2xx without error key becomes http_<status>', () async {
    final c = clientFor((_) async => json(500, 'oops'));
    await expectLater(c.get('/me'), throwsA(apiError(500, 'http_500')));
  });

  test('sends bearer token and decodes json; 204 gives empty map', () async {
    late http.Request seen;
    final c = clientFor((r) async {
      seen = r;
      return r.method == 'POST' ? http.Response('', 204) : json(200, '{"a":1}');
    });
    expect(await c.get('/x'), {'a': 1});
    expect(seen.headers['authorization'], 'Bearer t');
    expect(await c.post('/y'), <String, dynamic>{});
    await c.delete('/z');
  });

  test('ApiClient throws NetworkError on SocketException', () async {
    final c = clientFor((_) async => throw const SocketException('down'));
    await expectLater(c.get('/me'), throwsA(isA<NetworkError>()));
  });

  test('ApiClient throws NetworkError on timeout', () async {
    final c = clientFor(
      (_) => Completer<http.Response>().future,
      timeout: const Duration(milliseconds: 20),
    );
    await expectLater(c.get('/me'), throwsA(isA<NetworkError>()));
  });

  test('ApiClient throws NetworkError on ClientException', () async {
    final c = clientFor((_) async => throw http.ClientException('boom'));
    await expectLater(c.get('/me'), throwsA(isA<NetworkError>()));
  });

  test('a per-call timeout overrides the client default', () async {
    Future<http.Response> slow(http.Request _) async {
      await Future<void>.delayed(const Duration(milliseconds: 100));
      return json(200, '{"ok":true}');
    }

    final c = clientFor(slow, timeout: const Duration(milliseconds: 20));
    await expectLater(c.post('/x'), throwsA(isA<NetworkError>()));
    expect(await c.post('/x', timeout: const Duration(seconds: 2)), {
      'ok': true,
    });
    expect(await c.get('/x', timeout: const Duration(seconds: 2)), {
      'ok': true,
    });
  });

  test('delete returns the decoded body', () async {
    final c = clientFor((_) async => json(200, '{"deleted":3}'));
    expect(await c.delete('/me/recordings'), {'deleted': 3});
    final c2 = clientFor((_) async => http.Response('', 204));
    expect(await c2.delete('/me'), isEmpty);
  });
}
