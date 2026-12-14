import 'dart:async';
import 'dart:io';
import 'dart:isolate';
import 'dart:typed_data';
import 'package:sherpa_onnx/sherpa_onnx.dart' as sherpa;
import '../../../core/audio/audio_archive.dart';

/// Runs native inference and file polling off the UI isolate. The microphone never waits for it.
Future<void> asrWorkerMain(List<Object> args) async {
  final output = args[0] as SendPort;
  final model = args[1] as String;
  final archive = AudioArchive(Directory(args[2] as String));
  final base = args[3] as int;
  final commands = ReceivePort();
  var stopping = false;
  var aborted = false;
  commands.listen((command) {
    if (command == 'finish') stopping = true;
    if (command == 'abort') {
      aborted = true;
      stopping = true;
    }
  });
  sherpa.OfflineRecognizer? recognizer;
  sherpa.VoiceActivityDetector? vad;
  try {
    sherpa.initBindings();
    recognizer = sherpa.OfflineRecognizer(
      sherpa.OfflineRecognizerConfig(
        model: sherpa.OfflineModelConfig(
          senseVoice: sherpa.OfflineSenseVoiceModelConfig(
            model: '$model/model.int8.onnx',
            language: 'auto',
            useInverseTextNormalization: true,
          ),
          tokens: '$model/tokens.txt',
          numThreads: 2,
          debug: false,
          provider: 'cpu',
        ),
      ),
    );
    vad = sherpa.VoiceActivityDetector(
      config: sherpa.VadModelConfig(
        sileroVad: sherpa.SileroVadModelConfig(
          model: '$model/silero_vad.onnx',
          minSilenceDuration: .5,
          maxSpeechDuration: 12,
        ),
        debug: false,
      ),
      bufferSizeInSeconds: 30,
    );
    output.send({'type': 'ready', 'port': commands.sendPort});
    var cursor = base;
    var tail = Float32List(0);
    void decodeReady() {
      while (!vad!.isEmpty()) {
        final segment = vad.front();
        vad.pop();
        final stream = recognizer!.createStream();
        try {
          stream.acceptWaveform(samples: segment.samples, sampleRate: 16000);
          recognizer.decode(stream);
          final text = recognizer
              .getResult(stream)
              .text
              .replaceAll(RegExp(r'<\|[^|]*\|>'), '')
              .trim();
          if (text.isNotEmpty) {
            output.send({
              'type': 'segment',
              'start': base + segment.start,
              'end': (base + segment.start + segment.samples.length).clamp(
                base,
                cursor,
              ),
              'text': text,
            });
          }
        } finally {
          stream.free();
        }
      }
    }

    while (!aborted) {
      final bytes = await archive.read(cursor, 16000);
      if (bytes.isEmpty) {
        if (stopping) break;
        await Future<void>.delayed(const Duration(milliseconds: 150));
        continue;
      }
      final samples = Float32List(tail.length + bytes.length ~/ 2);
      samples.setAll(0, tail);
      final view = ByteData.sublistView(bytes);
      for (var i = 0; i < bytes.length ~/ 2; i++) {
        samples[tail.length + i] = view.getInt16(i * 2, Endian.little) / 32768;
      }
      cursor += bytes.length ~/ 2;
      var offset = 0;
      while (offset + 512 <= samples.length) {
        vad.acceptWaveform(
          Float32List.sublistView(samples, offset, offset + 512),
        );
        offset += 512;
        decodeReady();
      }
      tail = Float32List.fromList(samples.sublist(offset));
      output.send({
        'type': 'progress',
        'read': cursor,
        'available': await archive.sampleCount,
      });
    }
    if (!aborted) {
      if (tail.isNotEmpty) {
        final padded = Float32List(512)..setAll(0, tail);
        vad.acceptWaveform(padded);
      }
      vad.flush();
      decodeReady();
      output.send({'type': 'done', 'read': cursor});
    }
  } catch (e) {
    output.send({'type': 'error', 'message': '本机识别失败：$e'});
  } finally {
    recognizer?.free();
    vad?.free();
    commands.close();
    output.send({'type': 'closed'});
  }
}
