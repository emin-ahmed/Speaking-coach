// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for French (`fr`).
class AppLocalizationsFr extends AppLocalizations {
  AppLocalizationsFr([String locale = 'fr']) : super(locale);

  @override
  String get appTitle => 'Coach de conversation';

  @override
  String get loading => 'Chargement…';

  @override
  String get retry => 'Réessayer';

  @override
  String get errorGeneric =>
      'Une erreur est survenue. Vérifiez votre connexion.';

  @override
  String get consentTitle => 'Avant de commencer';

  @override
  String get consentBody =>
      'Vos conversations sont enregistrées pour que le coach puisse vous comprendre et corriger vos erreurs.\n\nL\'audio est supprimé automatiquement après 30 jours.\n\nVous pouvez supprimer vos enregistrements ou votre compte à tout moment.';

  @override
  String get consentAccept => 'J\'accepte';

  @override
  String get homeTitle => 'Pratiquer';

  @override
  String get languageFrench => 'Français';

  @override
  String get languageEnglish => 'English';

  @override
  String reviewCardTitle(int count, int minutes) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Réviser $count erreurs, environ $minutes min',
      one: 'Réviser 1 erreur, environ $minutes min',
    );
    return '$_temp0';
  }

  @override
  String get notebookLink => 'Mon carnet d\'erreurs';

  @override
  String get scenariosTitle => 'Choisissez une situation';

  @override
  String get scenariosEmpty => 'Bientôt disponible';

  @override
  String get sessionStartFailed => 'Impossible de démarrer la conversation.';

  @override
  String get sessionTitle => 'Conversation';

  @override
  String get feedbackTitle => 'Bilan';

  @override
  String get notebookTitle => 'Carnet d\'erreurs';

  @override
  String get reviewTitle => 'Révision';

  @override
  String get noSpeech =>
      'Je n\'ai rien entendu. Parlez plus près du micro et réessayez.';

  @override
  String get weakConnection =>
      'Connexion faible. Appuyez sur Réessayer pour renvoyer votre message.';

  @override
  String get coachUnavailable =>
      'Le coach est indisponible pour le moment. Réessayez dans un instant.';

  @override
  String get audioTooLong => 'Message trop long. Parlez moins d\'une minute.';

  @override
  String get micPermission =>
      'Autorisez le micro dans les réglages pour parler.';

  @override
  String get holdToTalk => 'Maintenez pour parler';

  @override
  String get releaseToSend => 'Relâchez pour envoyer';

  @override
  String get sending => 'Envoi…';

  @override
  String get hintButton => 'Aide-moi';

  @override
  String get repeatButton => 'Répéter';

  @override
  String get finishButton => 'Terminer';

  @override
  String get askHelpButton => 'Question';

  @override
  String get helpSheetTitle => 'Posez votre question';

  @override
  String get helpFieldHint => 'Écrivez en arabe ou en lettres latines';

  @override
  String get helpSend => 'Envoyer';

  @override
  String get helpMicHint =>
      'Maintenez le micro pour poser la question à voix haute';

  @override
  String get phraseToTry => 'À essayer';

  @override
  String get endingSession => 'Préparation du bilan…';

  @override
  String get endFailed =>
      'Impossible de terminer la conversation. Vérifiez votre connexion.';

  @override
  String get sessionLost =>
      'Cette conversation n\'est plus ouverte sur cet appareil.';

  @override
  String get backHome => 'Retour à l\'accueil';
}
