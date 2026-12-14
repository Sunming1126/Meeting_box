import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:meeting_mobile/core/audio/native_audio_bridge.dart';
import 'package:meeting_mobile/core/audio/audio_archive.dart';
import 'package:meeting_mobile/core/types/entity_id.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'native foreground capture persists PCM and keeps the shared microphone when another consumer leaves',
    (tester) async {
      final primary = Recorder();
      final second = Recorder();
      final id = entityId();
      final path = await primary.archivePath(id);
      var received = 0;
      final subscription = primary.audio.listen((b) => received += b.length);
      try {
        await primary.startOffline(id);
        await Future<void>.delayed(const Duration(milliseconds: 900));
        final archive = AudioArchive(Directory(path));
        final first = await archive.sampleCount;
        expect(first, greaterThan(0));
        await second.startLive();
        await Future<void>.delayed(const Duration(milliseconds: 350));
        await second.stop();
        final before = await archive.sampleCount;
        await Future<void>.delayed(const Duration(milliseconds: 500));
        expect(await archive.sampleCount, greaterThan(before));
        await primary.mute(true);
        final muted = await archive.sampleCount;
        await Future<void>.delayed(const Duration(milliseconds: 350));
        expect(await archive.sampleCount, muted);
        await primary.mute(false);
        await Future<void>.delayed(const Duration(milliseconds: 350));
        await primary.stop();
        final manifest =
            jsonDecode(await File('$path/manifest.json').readAsString()) as Map;
        expect(manifest['complete'], true);
        expect(manifest['totalSamples'], await archive.sampleCount);
        expect(received, greaterThan(0));
        expect((manifest['events'] as List).length, 2);
        final wave = await archive.createWave(File('$path/replay.wav'));
        expect(await wave.length(), 44 + (await archive.sampleCount) * 2);
      } finally {
        await second.stop();
        await primary.stop();
        await subscription.cancel();
      }
    },
    timeout: const Timeout(Duration(minutes: 2)),
  );
}
