import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

const String apiUrl = String.fromEnvironment(
  'API_URL',
  defaultValue: 'http://localhost:8000',
);

class ApiError implements Exception {
  const ApiError(this.status, this.code, [this.reason]);
  final int status;
  final String code;
  final String? reason;

  @override
  String toString() => 'ApiError($status, $code, $reason)';
}

class NetworkError implements Exception {
  const NetworkError(this.cause);
  final Object cause;

  @override
  String toString() => 'NetworkError($cause)';
}

/// `/end` and `POST /feedback` generate the report synchronously (an LLM call, then up to five
/// speech syntheses): far slower than the usual call.
const Duration longTimeout = Duration(seconds: 90);

class ApiClient {
  ApiClient({
    required this.baseUrl,
    required this.token,
    http.Client? client,
    this.timeout = const Duration(seconds: 25),
  }) : _client = client ?? http.Client();

  final String baseUrl;
  final Future<String?> Function() token;
  final Duration timeout;
  final http.Client _client;

  Uri _uri(String path) => Uri.parse('$baseUrl$path');

  Future<Map<String, String>> _headers([Map<String, String>? extra]) async {
    final t = await token();
    return {if (t != null) 'Authorization': 'Bearer $t', ...?extra};
  }

  Future<Map<String, dynamic>> get(String path, {Duration? timeout}) async =>
      _decode(
        await _send(
          () async => _client.get(_uri(path), headers: await _headers()),
          timeout,
        ),
      );

  Future<Map<String, dynamic>> post(
    String path, {
    Map<String, dynamic>? body,
    Duration? timeout,
  }) async {
    final headers = await _headers({'Content-Type': 'application/json'});
    return _decode(
      await _send(
        () async => _client.post(
          _uri(path),
          headers: headers,
          body: body == null ? null : jsonEncode(body),
        ),
        timeout,
      ),
    );
  }

  Future<Map<String, dynamic>> upload(
    String path, {
    required Map<String, String> fields,
    File? file,
    String fileField = 'audio',
  }) async {
    final headers = await _headers();
    return _decode(
      await _send(() async {
        final req = http.MultipartRequest('POST', _uri(path))
          ..headers.addAll(headers)
          ..fields.addAll(fields);
        if (file != null) {
          req.files.add(
            await http.MultipartFile.fromPath(fileField, file.path),
          );
        }
        return http.Response.fromStream(await _client.send(req));
      }),
    );
  }

  Future<Map<String, dynamic>> delete(String path) async => _decode(
    await _send(
      () async => _client.delete(_uri(path), headers: await _headers()),
    ),
  );

  Future<http.Response> _send(
    Future<http.Response> Function() call, [
    Duration? override,
  ]) async {
    try {
      return await call().timeout(override ?? timeout);
    } on SocketException catch (e) {
      throw NetworkError(e);
    } on TimeoutException catch (e) {
      throw NetworkError(e);
    } on http.ClientException catch (e) {
      throw NetworkError(e);
    }
  }

  Map<String, dynamic> _decode(http.Response r) {
    Object? body;
    if (r.bodyBytes.isNotEmpty) {
      try {
        body = jsonDecode(utf8.decode(r.bodyBytes));
      } on FormatException {
        body = null;
      }
    }
    final map = body is Map<String, dynamic> ? body : null;
    if (r.statusCode >= 200 && r.statusCode < 300) {
      return map ?? <String, dynamic>{};
    }
    final error = map?['error'];
    if (error is String) {
      throw ApiError(r.statusCode, error, map?['reason']?.toString());
    }
    throw ApiError(
      r.statusCode,
      r.statusCode == 401 ? 'unauthorized' : 'http_${r.statusCode}',
    );
  }
}
