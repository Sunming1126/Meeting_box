import 'package:flutter/material.dart';
import 'package:liquid_glass_widgets/liquid_glass_widgets.dart';
import 'package:meeting_mobile/app/meeting_app.dart';
import 'app_services.dart';
import '../features/meetings/presentation/pages/offline_workspace_page.dart';

Future<void> bootstrap() async {
  WidgetsFlutterBinding.ensureInitialized();
  await LiquidGlassWidgets.initialize();
  final services = await AppServices.open();
  runApp(
    LiquidGlassWidgets.wrap(
      child: MeetingApp(home: OfflineWorkspacePage(services: services)),
    ),
  );
}
