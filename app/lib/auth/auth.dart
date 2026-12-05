import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../api/api_client.dart';
import '../api/models.dart';

const _tokenKey = 'auth_token';

final secureStorageProvider = Provider<FlutterSecureStorage>(
  (ref) => const FlutterSecureStorage(),
);

/// Dev-mode sign-in: stores a token from `POST /dev/login` on first use.
class Auth {
  Auth(this._storage, {ApiClient? loginClient, String baseUrl = apiUrl})
    : _loginClient =
          loginClient ?? ApiClient(baseUrl: baseUrl, token: () async => null);

  final FlutterSecureStorage _storage;
  final ApiClient _loginClient;

  Future<String?> token() => _storage.read(key: _tokenKey);

  Future<void> clear() => _storage.delete(key: _tokenKey);

  Future<String> ensureToken() async {
    final existing = await token();
    if (existing != null) return existing;
    final res = await _loginClient.post('/dev/login');
    final t = res['token'] as String;
    await _storage.write(key: _tokenKey, value: t);
    return t;
  }
}

final authProvider = Provider<Auth>(
  (ref) => Auth(ref.watch(secureStorageProvider)),
);

final apiClientProvider = Provider<ApiClient>((ref) {
  final auth = ref.watch(authProvider);
  return ApiClient(baseUrl: apiUrl, token: auth.token);
});

final meProvider = FutureProvider<User>((ref) async {
  final auth = ref.watch(authProvider);
  final api = ref.watch(apiClientProvider);
  await auth.ensureToken();
  try {
    return User.fromJson(await api.get('/me'));
  } on ApiError catch (e) {
    if (e.status != 401) rethrow;
    await auth.clear();
    await auth.ensureToken();
    return User.fromJson(await api.get('/me'));
  }
});
