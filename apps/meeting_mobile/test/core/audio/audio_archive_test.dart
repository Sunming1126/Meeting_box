import 'dart:io';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/core/audio/audio_archive.dart';
import 'package:meeting_mobile/core/audio/pcm_frame_buffer.dart';

void main() {
  test(
    'short microphone frames preserve the legacy upload size and final tail without losing bytes',
    () {
      final buffer = PcmFrameBuffer();
      final result = BytesBuilder();
      final expected = Uint8List.fromList(List.generate(35200, (i) => i % 251));
      for (var i = 0; i < expected.length; i += 1600) {
        for (final frame in buffer.add(
          Uint8List.sublistView(expected, i, i + 1600),
        )) {
          expect(frame.length, 32000);
          result.add(frame);
        }
      }
      final tail = buffer.flush();
      expect(tail.length, 3200);
      result.add(tail);
      expect(result.takeBytes(), expected);
    },
  );
  test(
    'crash recovery reads across chunks and ignores an incomplete final PCM sample',
    () async {
      final dir = await Directory.systemTemp.createTemp('audio-archive-');
      await File(
        '${dir.path}/000000.pcm',
      ).writeAsBytes([0, 0, 1, 0, 2, 0, 3, 0]);
      await File(
        '${dir.path}/000001.pcm',
      ).writeAsBytes([4, 0, 5, 0, 6, 0, 255]);
      final archive = AudioArchive(dir);
      expect(await archive.sampleCount, 7);
      expect(await archive.read(2, 4), [2, 0, 3, 0, 4, 0, 5, 0]);
      final wave = await archive.createWave(File('${dir.path}/replay.wav'));
      final bytes = await wave.readAsBytes();
      expect(bytes.length, 44 + 14);
      expect(ByteData.sublistView(bytes).getUint32(40, Endian.little), 14);
      expect(bytes.sublist(44), [0, 0, 1, 0, 2, 0, 3, 0, 4, 0, 5, 0, 6, 0]);
      final clip = await archive.createWave(
        File('${dir.path}/clip.wav'),
        startSample: 2,
        endSample: 6,
      );
      final clipBytes = await clip.readAsBytes();
      expect(clipBytes.sublist(44), [2, 0, 3, 0, 4, 0, 5, 0]);
      expect(ByteData.sublistView(clipBytes).getUint32(40, Endian.little), 8);
      await File('${dir.path}/000001.pcm').rename('${dir.path}/000002.pcm');
      await expectLater(archive.scan(), throwsStateError);
      await dir.delete(recursive: true);
    },
  );
}
