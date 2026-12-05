import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:material_ui/material_ui.dart' show GlobalMaterialLocalizations;
import 'package:intl/intl.dart' as intl;

import 'app_localizations_fr.dart';

// ignore_for_file: type=lint

/// Callers can lookup localized strings with an instance of AppLocalizations
/// returned by `AppLocalizations.of(context)`.
///
/// Applications need to include `AppLocalizations.delegate()` in their app's
/// `localizationDelegates` list, and the locales they support in the app's
/// `supportedLocales` list. For example:
///
/// ```dart
/// import 'l10n/app_localizations.dart';
///
/// return MaterialApp(
///   localizationsDelegates: AppLocalizations.localizationsDelegates,
///   supportedLocales: AppLocalizations.supportedLocales,
///   home: MyApplicationHome(),
/// );
/// ```
///
/// ## Update pubspec.yaml
///
/// Please make sure to update your pubspec.yaml to include the following
/// packages:
///
/// ```yaml
/// dependencies:
///   # Internationalization support.
///   flutter_localizations:
///     sdk: flutter
///   intl: any # Use the pinned version from flutter_localizations
///
///   # Rest of dependencies
/// ```
///
/// ## iOS Applications
///
/// iOS applications define key application metadata, including supported
/// locales, in an Info.plist file that is built into the application bundle.
/// To configure the locales supported by your app, you’ll need to edit this
/// file.
///
/// First, open your project’s ios/Runner.xcworkspace Xcode workspace file.
/// Then, in the Project Navigator, open the Info.plist file under the Runner
/// project’s Runner folder.
///
/// Next, select the Information Property List item, select Add Item from the
/// Editor menu, then select Localizations from the pop-up menu.
///
/// Select and expand the newly-created Localizations item then, for each
/// locale your application supports, add a new item and select the locale
/// you wish to add from the pop-up menu in the Value field. This list should
/// be consistent with the languages listed in the AppLocalizations.supportedLocales
/// property.
abstract class AppLocalizations {
  AppLocalizations(String locale)
    : localeName = intl.Intl.canonicalizedLocale(locale.toString());

  final String localeName;

  static AppLocalizations of(BuildContext context) {
    return Localizations.of<AppLocalizations>(context, AppLocalizations)!;
  }

  static const LocalizationsDelegate<AppLocalizations> delegate =
      _AppLocalizationsDelegate();

  /// A list of this localizations delegate along with the default localizations
  /// delegates.
  ///
  /// Returns a list of localizations delegates containing this delegate along with
  /// GlobalMaterialLocalizations.delegates.
  ///
  /// Additional delegates can be added by appending to this list in
  /// MaterialApp. This list does not have to be used at all if a custom list
  /// of delegates is preferred or required.
  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates =
      <LocalizationsDelegate<dynamic>>[
        delegate,
        ...GlobalMaterialLocalizations.delegates,
      ];

  /// A list of this localizations delegate's supported locales.
  static const List<Locale> supportedLocales = <Locale>[Locale('fr')];

  /// No description provided for @appTitle.
  ///
  /// In fr, this message translates to:
  /// **'Coach de conversation'**
  String get appTitle;

  /// No description provided for @loading.
  ///
  /// In fr, this message translates to:
  /// **'Chargement…'**
  String get loading;

  /// No description provided for @retry.
  ///
  /// In fr, this message translates to:
  /// **'Réessayer'**
  String get retry;

  /// No description provided for @errorGeneric.
  ///
  /// In fr, this message translates to:
  /// **'Une erreur est survenue. Vérifiez votre connexion.'**
  String get errorGeneric;

  /// No description provided for @consentTitle.
  ///
  /// In fr, this message translates to:
  /// **'Avant de commencer'**
  String get consentTitle;

  /// No description provided for @consentBody.
  ///
  /// In fr, this message translates to:
  /// **'Vos conversations sont enregistrées pour que le coach puisse vous comprendre et corriger vos erreurs.\n\nL\'audio est supprimé automatiquement après 30 jours.\n\nVous pouvez supprimer vos enregistrements ou votre compte à tout moment.'**
  String get consentBody;

  /// No description provided for @consentAccept.
  ///
  /// In fr, this message translates to:
  /// **'J\'accepte'**
  String get consentAccept;

  /// No description provided for @homeTitle.
  ///
  /// In fr, this message translates to:
  /// **'Pratiquer'**
  String get homeTitle;

  /// No description provided for @languageFrench.
  ///
  /// In fr, this message translates to:
  /// **'Français'**
  String get languageFrench;

  /// No description provided for @languageEnglish.
  ///
  /// In fr, this message translates to:
  /// **'English'**
  String get languageEnglish;

  /// No description provided for @reviewCardTitle.
  ///
  /// In fr, this message translates to:
  /// **'{count, plural, =1{Réviser 1 erreur, environ {minutes} min} other{Réviser {count} erreurs, environ {minutes} min}}'**
  String reviewCardTitle(int count, int minutes);

  /// No description provided for @notebookLink.
  ///
  /// In fr, this message translates to:
  /// **'Mon carnet d\'erreurs'**
  String get notebookLink;

  /// No description provided for @scenariosTitle.
  ///
  /// In fr, this message translates to:
  /// **'Choisissez une situation'**
  String get scenariosTitle;

  /// No description provided for @scenariosEmpty.
  ///
  /// In fr, this message translates to:
  /// **'Bientôt disponible'**
  String get scenariosEmpty;

  /// No description provided for @sessionStartFailed.
  ///
  /// In fr, this message translates to:
  /// **'Impossible de démarrer la conversation.'**
  String get sessionStartFailed;

  /// No description provided for @sessionTitle.
  ///
  /// In fr, this message translates to:
  /// **'Conversation'**
  String get sessionTitle;

  /// No description provided for @feedbackTitle.
  ///
  /// In fr, this message translates to:
  /// **'Bilan'**
  String get feedbackTitle;

  /// No description provided for @notebookTitle.
  ///
  /// In fr, this message translates to:
  /// **'Carnet d\'erreurs'**
  String get notebookTitle;

  /// No description provided for @reviewTitle.
  ///
  /// In fr, this message translates to:
  /// **'Révision'**
  String get reviewTitle;

  /// No description provided for @noSpeech.
  ///
  /// In fr, this message translates to:
  /// **'Je n\'ai rien entendu. Parlez plus près du micro et réessayez.'**
  String get noSpeech;

  /// No description provided for @weakConnection.
  ///
  /// In fr, this message translates to:
  /// **'Connexion faible. Appuyez sur Réessayer pour renvoyer votre message.'**
  String get weakConnection;

  /// No description provided for @coachUnavailable.
  ///
  /// In fr, this message translates to:
  /// **'Le coach est indisponible pour le moment. Réessayez dans un instant.'**
  String get coachUnavailable;

  /// No description provided for @audioTooLong.
  ///
  /// In fr, this message translates to:
  /// **'Message trop long. Parlez moins d\'une minute.'**
  String get audioTooLong;

  /// No description provided for @micPermission.
  ///
  /// In fr, this message translates to:
  /// **'Autorisez le micro dans les réglages pour parler.'**
  String get micPermission;

  /// No description provided for @holdToTalk.
  ///
  /// In fr, this message translates to:
  /// **'Maintenez pour parler'**
  String get holdToTalk;

  /// No description provided for @releaseToSend.
  ///
  /// In fr, this message translates to:
  /// **'Relâchez pour envoyer'**
  String get releaseToSend;

  /// No description provided for @sending.
  ///
  /// In fr, this message translates to:
  /// **'Envoi…'**
  String get sending;

  /// No description provided for @hintButton.
  ///
  /// In fr, this message translates to:
  /// **'Aide-moi'**
  String get hintButton;

  /// No description provided for @repeatButton.
  ///
  /// In fr, this message translates to:
  /// **'Répéter'**
  String get repeatButton;

  /// No description provided for @finishButton.
  ///
  /// In fr, this message translates to:
  /// **'Terminer'**
  String get finishButton;

  /// No description provided for @askHelpButton.
  ///
  /// In fr, this message translates to:
  /// **'Question'**
  String get askHelpButton;

  /// No description provided for @helpSheetTitle.
  ///
  /// In fr, this message translates to:
  /// **'Posez votre question'**
  String get helpSheetTitle;

  /// No description provided for @helpFieldHint.
  ///
  /// In fr, this message translates to:
  /// **'Écrivez en arabe ou en lettres latines'**
  String get helpFieldHint;

  /// No description provided for @helpSend.
  ///
  /// In fr, this message translates to:
  /// **'Envoyer'**
  String get helpSend;

  /// No description provided for @helpMicHint.
  ///
  /// In fr, this message translates to:
  /// **'Maintenez le micro pour poser la question à voix haute'**
  String get helpMicHint;

  /// No description provided for @phraseToTry.
  ///
  /// In fr, this message translates to:
  /// **'À essayer'**
  String get phraseToTry;

  /// No description provided for @endingSession.
  ///
  /// In fr, this message translates to:
  /// **'Préparation du bilan…'**
  String get endingSession;

  /// No description provided for @endFailed.
  ///
  /// In fr, this message translates to:
  /// **'Impossible de terminer la conversation. Vérifiez votre connexion.'**
  String get endFailed;

  /// No description provided for @sessionLost.
  ///
  /// In fr, this message translates to:
  /// **'Cette conversation n\'est plus ouverte sur cet appareil.'**
  String get sessionLost;

  /// No description provided for @backHome.
  ///
  /// In fr, this message translates to:
  /// **'Retour à l\'accueil'**
  String get backHome;

  /// No description provided for @feedbackFluency.
  ///
  /// In fr, this message translates to:
  /// **'Fluidité'**
  String get feedbackFluency;

  /// No description provided for @feedbackPronunciation.
  ///
  /// In fr, this message translates to:
  /// **'Prononciation'**
  String get feedbackPronunciation;

  /// No description provided for @feedbackNewWords.
  ///
  /// In fr, this message translates to:
  /// **'Nouveaux mots'**
  String get feedbackNewWords;

  /// No description provided for @feedbackCorrectionsTitle.
  ///
  /// In fr, this message translates to:
  /// **'À corriger'**
  String get feedbackCorrectionsTitle;

  /// No description provided for @feedbackNoCorrections.
  ///
  /// In fr, this message translates to:
  /// **'Aucune erreur à corriger, bravo !'**
  String get feedbackNoCorrections;

  /// No description provided for @feedbackPending.
  ///
  /// In fr, this message translates to:
  /// **'Le bilan est encore en préparation. Actualisez dans un instant.'**
  String get feedbackPending;

  /// No description provided for @feedbackFailed.
  ///
  /// In fr, this message translates to:
  /// **'Le bilan n\'a pas pu être préparé.'**
  String get feedbackFailed;

  /// No description provided for @feedbackRefresh.
  ///
  /// In fr, this message translates to:
  /// **'Actualiser'**
  String get feedbackRefresh;

  /// No description provided for @practiceAgain.
  ///
  /// In fr, this message translates to:
  /// **'Pratiquer encore'**
  String get practiceAgain;

  /// No description provided for @playAudio.
  ///
  /// In fr, this message translates to:
  /// **'Écouter'**
  String get playAudio;

  /// No description provided for @notebookTabToReview.
  ///
  /// In fr, this message translates to:
  /// **'À revoir'**
  String get notebookTabToReview;

  /// No description provided for @notebookTabAll.
  ///
  /// In fr, this message translates to:
  /// **'Toutes'**
  String get notebookTabAll;

  /// No description provided for @notebookTabMastered.
  ///
  /// In fr, this message translates to:
  /// **'Maîtrisées'**
  String get notebookTabMastered;

  /// No description provided for @notebookEmptyToReview.
  ///
  /// In fr, this message translates to:
  /// **'Rien à revoir pour le moment.'**
  String get notebookEmptyToReview;

  /// No description provided for @notebookEmptyAll.
  ///
  /// In fr, this message translates to:
  /// **'Votre carnet est vide.'**
  String get notebookEmptyAll;

  /// No description provided for @notebookEmptyMastered.
  ///
  /// In fr, this message translates to:
  /// **'Aucune phrase maîtrisée pour l\'instant.'**
  String get notebookEmptyMastered;

  /// No description provided for @savedToNotebook.
  ///
  /// In fr, this message translates to:
  /// **'Enregistré dans le carnet'**
  String get savedToNotebook;

  /// No description provided for @saveTooLong.
  ///
  /// In fr, this message translates to:
  /// **'Phrase trop longue pour le carnet.'**
  String get saveTooLong;

  /// No description provided for @saveFailed.
  ///
  /// In fr, this message translates to:
  /// **'Impossible d\'enregistrer la phrase.'**
  String get saveFailed;

  /// No description provided for @reviewEmpty.
  ///
  /// In fr, this message translates to:
  /// **'Rien à réviser'**
  String get reviewEmpty;

  /// No description provided for @reviewHoldToSay.
  ///
  /// In fr, this message translates to:
  /// **'Maintenez le micro et dites la phrase'**
  String get reviewHoldToSay;

  /// No description provided for @reviewCorrect.
  ///
  /// In fr, this message translates to:
  /// **'Correct !'**
  String get reviewCorrect;

  /// No description provided for @reviewIncorrect.
  ///
  /// In fr, this message translates to:
  /// **'Pas tout à fait.'**
  String get reviewIncorrect;

  /// No description provided for @reviewHeard.
  ///
  /// In fr, this message translates to:
  /// **'J\'ai entendu : {said}'**
  String reviewHeard(String said);

  /// No description provided for @reviewNext.
  ///
  /// In fr, this message translates to:
  /// **'Suivant'**
  String get reviewNext;

  /// No description provided for @reviewProgress.
  ///
  /// In fr, this message translates to:
  /// **'{current} / {total}'**
  String reviewProgress(int current, int total);

  /// No description provided for @reviewDoneTitle.
  ///
  /// In fr, this message translates to:
  /// **'Révision terminée'**
  String get reviewDoneTitle;

  /// No description provided for @reviewDoneCounts.
  ///
  /// In fr, this message translates to:
  /// **'Correctes : {correct} · À retravailler : {incorrect}'**
  String reviewDoneCounts(int correct, int incorrect);

  /// No description provided for @limitDuration.
  ///
  /// In fr, this message translates to:
  /// **'Temps écoulé'**
  String get limitDuration;

  /// No description provided for @limitTurns.
  ///
  /// In fr, this message translates to:
  /// **'Nombre maximum de tours atteint'**
  String get limitTurns;

  /// No description provided for @limitCost.
  ///
  /// In fr, this message translates to:
  /// **'Limite de la séance atteinte'**
  String get limitCost;

  /// No description provided for @helpTooLong.
  ///
  /// In fr, this message translates to:
  /// **'Question trop longue. Raccourcissez-la (500 caractères au maximum).'**
  String get helpTooLong;

  /// No description provided for @feedbackScoreOutOf.
  ///
  /// In fr, this message translates to:
  /// **'{value}/100'**
  String feedbackScoreOutOf(int value);

  /// No description provided for @settingsTitle.
  ///
  /// In fr, this message translates to:
  /// **'Réglages'**
  String get settingsTitle;

  /// No description provided for @settingsTooltip.
  ///
  /// In fr, this message translates to:
  /// **'Réglages'**
  String get settingsTooltip;

  /// No description provided for @settingsPrivacyTitle.
  ///
  /// In fr, this message translates to:
  /// **'Mes données'**
  String get settingsPrivacyTitle;

  /// No description provided for @deleteRecordings.
  ///
  /// In fr, this message translates to:
  /// **'Supprimer mes enregistrements'**
  String get deleteRecordings;

  /// No description provided for @deleteRecordingsConfirm.
  ///
  /// In fr, this message translates to:
  /// **'Vos enregistrements audio seront supprimés. Vos textes et votre carnet restent.'**
  String get deleteRecordingsConfirm;

  /// No description provided for @deleteRecordingsDone.
  ///
  /// In fr, this message translates to:
  /// **'{count, plural, =0{Aucun enregistrement à supprimer} =1{1 enregistrement supprimé} other{{count} enregistrements supprimés}}'**
  String deleteRecordingsDone(int count);

  /// No description provided for @deleteAccount.
  ///
  /// In fr, this message translates to:
  /// **'Supprimer mon compte'**
  String get deleteAccount;

  /// No description provided for @deleteAccountConfirm.
  ///
  /// In fr, this message translates to:
  /// **'Votre compte, vos conversations, votre carnet et vos enregistrements seront supprimés définitivement.'**
  String get deleteAccountConfirm;

  /// No description provided for @deleteFailed.
  ///
  /// In fr, this message translates to:
  /// **'La suppression a échoué. Vérifiez votre connexion et réessayez.'**
  String get deleteFailed;

  /// No description provided for @confirmDelete.
  ///
  /// In fr, this message translates to:
  /// **'Supprimer'**
  String get confirmDelete;

  /// No description provided for @cancel.
  ///
  /// In fr, this message translates to:
  /// **'Annuler'**
  String get cancel;
}

class _AppLocalizationsDelegate
    extends LocalizationsDelegate<AppLocalizations> {
  const _AppLocalizationsDelegate();

  @override
  Future<AppLocalizations> load(Locale locale) {
    return SynchronousFuture<AppLocalizations>(lookupAppLocalizations(locale));
  }

  @override
  bool isSupported(Locale locale) =>
      <String>['fr'].contains(locale.languageCode);

  @override
  bool shouldReload(_AppLocalizationsDelegate old) => false;
}

AppLocalizations lookupAppLocalizations(Locale locale) {
  // Lookup logic when only language code is specified.
  switch (locale.languageCode) {
    case 'fr':
      return AppLocalizationsFr();
  }

  throw FlutterError(
    'AppLocalizations.delegate failed to load unsupported locale "$locale". This is likely '
    'an issue with the localizations generation tool. Please file an issue '
    'on GitHub with a reproducible sample app and the gen-l10n configuration '
    'that was used.',
  );
}
