import 'package:material_ui/material_ui.dart';

import '../l10n/app_localizations.dart';

/// Placeholder; replaced in a later task.
class NotebookScreen extends StatelessWidget {
  const NotebookScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(AppLocalizations.of(context).notebookTitle)),
    );
  }
}
