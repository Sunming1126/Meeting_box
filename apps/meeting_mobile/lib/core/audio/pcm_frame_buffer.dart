import 'dart:typed_data';

/// Keeps legacy uploads at one second even when the shared microphone emits short frames.
class PcmFrameBuffer {
  PcmFrameBuffer({this.frameBytes = 32000});
  final int frameBytes;
  final _buffer = BytesBuilder(copy: false);
  List<Uint8List> add(Uint8List pcm) {
    _buffer.add(pcm);
    if (_buffer.length < frameBytes) return const [];
    final bytes = _buffer.takeBytes();
    final frames = <Uint8List>[];
    var offset = 0;
    while (offset + frameBytes <= bytes.length) {
      frames.add(Uint8List.sublistView(bytes, offset, offset + frameBytes));
      offset += frameBytes;
    }
    if (offset < bytes.length) {
      _buffer.add(Uint8List.sublistView(bytes, offset));
    }
    return frames;
  }

  Uint8List flush() => _buffer.takeBytes();
}
