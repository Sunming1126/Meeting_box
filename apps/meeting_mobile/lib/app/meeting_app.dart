import 'package:flutter/material.dart';
import 'package:meeting_mobile/meeting.dart';
import 'package:meeting_mobile/app/theme/app_colors.dart';

import 'package:meeting_mobile/features/meetings/presentation/pages/meeting_home_page.dart';

class MeetingApp extends StatelessWidget {
  const MeetingApp({super.key, this.controller, this.home});
  final MeetingController? controller;
  final Widget? home;

  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    title: '盒子会议',
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(
        seedColor: blue,
      ).copyWith(primary: blue, onSurface: ink, surface: Colors.white),
      scaffoldBackgroundColor: const Color(0xfff5f5fa),
      appBarTheme: const AppBarTheme(
        backgroundColor: Color(0xfff5f5fa),
        foregroundColor: ink,
        surfaceTintColor: Colors.transparent,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(0, 52),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: mist,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide.none,
        ),
      ),
    ),
    home: home ?? MeetingHome(controller: controller),
  );
}
