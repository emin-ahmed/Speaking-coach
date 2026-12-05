import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:speaking_coach/api/api_client.dart';
import 'package:speaking_coach/auth/auth.dart';
import 'package:speaking_coach/home_providers.dart';
import 'package:speaking_coach/l10n/app_localizations.dart';
import 'package:speaking_coach/screens/notebook_screen.dart';

class _Fr extends PracticeLanguage {
  @override
  String build() => 'fr';
}

Map<String, dynamic> mistake(String id, {String? original, String? audio}) => {
  'id': id,
  'original': original,
  'corrected': 'phrase $id',
  'explanation': 'شرح $id',
  'category': 'grammar',
  'source': 'feedback',
  'status': 'to_review',
  'due_at': null,
  'audio_url': audio,
  'session_id': null,
};

void main() {
  testWidgets('tabs send the matching filter and language', (tester) async {
    final urls = <Uri>[];
    final api = ApiClient(
      baseUrl: 'http://x',
      token: () async => 't',
      client: MockClient((req) async {
        urls.add(req.url);
        final items = req.url.queryParameters['filter'] == 'to_review'
            ? [mistake('a', original: 'faux', audio: 'http://a/a.mp3')]
            : <Map<String, dynamic>>[];
        return http.Response(
          jsonEncode({'items': items}),
          200,
          headers: {'content-type': 'application/json; charset=utf-8'},
        );
      }),
    );
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          apiClientProvider.overrideWithValue(api),
          practiceLanguageProvider.overrideWith(_Fr.new),
        ],
        child: const MaterialApp(
          locale: Locale('fr'),
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: [
            AppLocalizations.delegate,
            ...GlobalMaterialLocalizations.delegates,
          ],
          home: NotebookScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(urls.single.queryParameters, {
      'filter': 'to_review',
      'language': 'fr',
    });
    expect(find.text('phrase a'), findsOneWidget);
    expect(find.text('faux'), findsOneWidget);
    expect(find.text('شرح a'), findsOneWidget);
    expect(find.byIcon(Icons.volume_up), findsOneWidget);

    await tester.tap(find.text('Toutes'));
    await tester.pumpAndSettle();
    expect(urls.last.queryParameters['filter'], 'all');
    expect(find.text('Votre carnet est vide.'), findsOneWidget);

    await tester.tap(find.text('Maîtrisées'));
    await tester.pumpAndSettle();
    expect(urls.last.queryParameters['filter'], 'mastered');
    expect(
      find.text("Aucune phrase maîtrisée pour l'instant."),
      findsOneWidget,
    );
  });
}
