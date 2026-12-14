import 'dart:io';
import 'package:audioplayers/audioplayers.dart';
import '../../../core/audio/audio_archive.dart';

class SegmentPlaybackController {
  final AudioPlayer player = AudioPlayer();
  Future<void> play(String? audioPath, int start, int end) async {
    await player.stop();
    if (audioPath == null) throw StateError('该设备没有这场会议的录音');
    final file = await AudioArchive(Directory(audioPath)).createWave(
      File('$audioPath/replay.wav'),
      startSample: start,
      endSample: end,
    );
    await player.play(DeviceFileSource(file.path));
  }

  Future<void> stop() => player.stop();
  Future<void> dispose() => player.dispose();
}
