import 'dart:io';
import 'dart:math';
import 'dart:typed_data';

class AudioChunk {
  const AudioChunk(this.file, this.startSample, this.sampleCount);
  final File file;
  final int startSample, sampleCount;
}

/// Physical PCM lengths are authoritative after a crash, not a possibly stale manifest.
class AudioArchive {
  AudioArchive(this.directory);
  final Directory directory;
  Future<List<AudioChunk>> scan() async {
    if (!await directory.exists()) return const [];
    final files = await directory
        .list()
        .where((e) => e is File && RegExp(r'[/\\]\d{6}\.pcm$').hasMatch(e.path))
        .cast<File>()
        .toList();
    files.sort((a, b) => a.path.compareTo(b.path));
    final result = <AudioChunk>[];
    var samples = 0;
    for (var i = 0; i < files.length; i++) {
      final name = files[i].uri.pathSegments.last;
      if (name != '${i.toString().padLeft(6, '0')}.pcm') {
        throw StateError('录音分片缺失，不能生成完整会议');
      }
      final count = (await files[i].length()) ~/ 2;
      result.add(AudioChunk(files[i], samples, count));
      samples += count;
    }
    return result;
  }

  Future<int> get sampleCount async =>
      (await scan()).fold<int>(0, (n, c) => n + c.sampleCount);
  Future<Uint8List> read(int startSample, int maxSamples) async {
    if (startSample < 0 || maxSamples < 0) throw ArgumentError('无效采样范围');
    final bytes = BytesBuilder(copy: false);
    var remaining = maxSamples;
    for (final chunk in await scan()) {
      if (startSample >= chunk.startSample + chunk.sampleCount) continue;
      final offset = max(0, startSample - chunk.startSample);
      final count = min(remaining, chunk.sampleCount - offset);
      if (count <= 0) break;
      final file = await chunk.file.open();
      try {
        await file.setPosition(offset * 2);
        final data = await file.read(count * 2);
        bytes.add(data);
        remaining -= data.length ~/ 2;
      } finally {
        await file.close();
      }
      if (remaining == 0) break;
    }
    return bytes.takeBytes();
  }

  Future<File> createWave(
    File target, {
    int startSample = 0,
    int? endSample,
  }) async {
    final chunks = await scan();
    final total = chunks.fold<int>(0, (n, c) => n + c.sampleCount);
    final end = endSample ?? total;
    if (startSample < 0 || end > total || end <= startSample) {
      throw StateError('录音区间不存在或文件缺失');
    }
    final samples = end - startSample;
    if (samples > 0x7fffff00) throw StateError('录音过大');
    await target.parent.create(recursive: true);
    final temporary = File('${target.path}.part');
    final sink = temporary.openWrite();
    final header = ByteData(44);
    void ascii(int offset, String s) {
      for (var i = 0; i < s.length; i++) {
        header.setUint8(offset + i, s.codeUnitAt(i));
      }
    }

    ascii(0, 'RIFF');
    header.setUint32(4, 36 + samples * 2, Endian.little);
    ascii(8, 'WAVE');
    ascii(12, 'fmt ');
    header.setUint32(16, 16, Endian.little);
    header.setUint16(20, 1, Endian.little);
    header.setUint16(22, 1, Endian.little);
    header.setUint32(24, 16000, Endian.little);
    header.setUint32(28, 32000, Endian.little);
    header.setUint16(32, 2, Endian.little);
    header.setUint16(34, 16, Endian.little);
    ascii(36, 'data');
    header.setUint32(40, samples * 2, Endian.little);
    sink.add(header.buffer.asUint8List());
    try {
      for (final chunk in chunks) {
        final from = max(startSample, chunk.startSample) - chunk.startSample;
        final to =
            min(end, chunk.startSample + chunk.sampleCount) - chunk.startSample;
        if (to > from) {
          await sink.addStream(chunk.file.openRead(from * 2, to * 2));
        }
      }
      await sink.flush();
    } finally {
      await sink.close();
    }
    await temporary.rename(target.path);
    return target;
  }
}
