import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:speaking_coach/api/api_client.dart';
import 'package:speaking_coach/api/models.dart';
import 'package:speaking_coach/auth/auth.dart';
import 'package:speaking_coach/home_providers.dart';
import 'package:speaking_coach/l10n/app_localizations.dart';
import 'package:speaking_coach/screens/home_screen.dart';
import 'package:speaking_coach/screens/settings_screen.dart';

class _FakeAuth extends Auth {
  _FakeAuth() : super(const FlutterSecureStorage());
  bool cleared = false;
  @override
  Future<void> clear() async => cleared = true;
}

class _FakeLanguage extends PracticeLanguage {
  @override
  String build() => 'fr';
}

void main() {
  late List<String> calls;
  late _FakeAuth auth;
  late int meLoads;
  late int deleteStatus;

  setUp(() {
    calls = [];
    auth = _FakeAuth();
    meLoads = 0;
    deleteStatus = 200;
  });

  Widget app({String start = '/settings'}) {
    final api = ApiClient(
      baseUrl: 'http://x',
      token: () async => 't',
      client: MockClient((req) async {
        calls.add('${req.method} ${req.url.path}');
        if (req.url.path == '/me/recordings') {
          return http.Response(
            '{"deleted":2}',
            deleteStatus,
            headers: {'content-type': 'application/json'},
          );
        }
        return http.Response('', deleteStatus == 200 ? 204 : deleteStatus);
      }),
    );
    final router = GoRouter(
      initialLocation: start,
      routes: [
        GoRoute(path: '/', builder: (_, _) => const HomeScreen()),
        GoRoute(path: '/settings', builder: (_, _) => const SettingsScreen()),
      ],
    );
    return ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        authProvider.overrideWithValue(auth),
        practiceLanguageProvider.overrideWith(_FakeLanguage.new),
        reviewSummaryProvider.overrideWith(
          (ref, lang) async => const ReviewSummary(dueCount: 0, minutes: 0),
        ),
        scenariosProvider.overrideWith((ref, lang) async => const []),
        meProvider.overrideWith((ref) async {
          meLoads++;
          return User(
            id: 'u',
            interfaceLanguage: 'fr',
            levelFr: 'A2',
            levelEn: 'A2',
            recordingConsentAt: DateTime(2026),
          );
        }),
      ],
      child: Consumer(
        builder: (context, ref, _) {
          ref.watch(meProvider); // like the real router does
          return MaterialApp.router(
            locale: const Locale('fr'),
            supportedLocales: AppLocalizations.supportedLocales,
            localizationsDelegates: const [
              AppLocalizations.delegate,
              ...GlobalMaterialLocalizations.delegates,
            ],
            routerConfig: router,
          );
        },
      ),
    );
  }

  testWidgets('the home screen has a settings icon that opens /settings', (
    tester,
  ) async {
    await tester.pumpWidget(app(start: '/'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Réglages'));
    await tester.pumpAndSettle();
    expect(find.text('Supprimer mes enregistrements'), findsOneWidget);
  });

  testWidgets('delete recordings: cancel does nothing, confirm calls the API', (
    tester,
  ) async {
    await tester.pumpWidget(app());
    await tester.pumpAndSettle();
    await tester.tap(find.text('Supprimer mes enregistrements'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Annuler'));
    await tester.pumpAndSettle();
    expect(calls, isEmpty);

    await tester.tap(find.text('Supprimer mes enregistrements'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Supprimer'));
    await tester.pumpAndSettle();
    expect(calls, ['DELETE /me/recordings']);
    expect(find.text('2 enregistrements supprimés'), findsOneWidget);
    expect(auth.cleared, isFalse);
  });

  testWidgets(
    'delete account: cancel does nothing, confirm deletes and signs out',
    (tester) async {
      await tester.pumpWidget(app());
      await tester.pumpAndSettle();
      final loads = meLoads;
      await tester.tap(find.text('Supprimer mon compte'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Annuler'));
      await tester.pumpAndSettle();
      expect(calls, isEmpty);
      expect(auth.cleared, isFalse);

      await tester.tap(find.text('Supprimer mon compte'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Supprimer'));
      await tester.pumpAndSettle();
      expect(calls, ['DELETE /me']);
      expect(auth.cleared, isTrue);
      expect(meLoads, loads + 1); // meProvider invalidated and reloaded
    },
  );

  testWidgets('a failed deletion keeps the account signed in and says so', (
    tester,
  ) async {
    deleteStatus = 500;
    await tester.pumpWidget(app());
    await tester.pumpAndSettle();
    await tester.tap(find.text('Supprimer mon compte'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Supprimer'));
    await tester.pumpAndSettle();
    expect(auth.cleared, isFalse);
    expect(find.textContaining('La suppression a échoué'), findsOneWidget);
  });
}
