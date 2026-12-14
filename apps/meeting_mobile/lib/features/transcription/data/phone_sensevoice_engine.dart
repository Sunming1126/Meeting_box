import 'dart:async';
import 'dart:isolate';
import '../application/asr_worker.dart';
import '../domain/asr_event.dart';

class PhoneSenseVoiceEngine {
  final _events = StreamController<AsrEvent>();
  final _ready = Completer<void>();
  final _done = Completer<void>();
  final _closed = Completer<void>();
  Object? _failure;
  ReceivePort? _port;
  Isolate? _isolate;
  SendPort? _commands;
  Stream<AsrEvent> get events => _events.stream;
  Future<void> start(
    String modelDirectory,
    String audioDirectory, {
    int resumeSample = 0,
  }) async {
    if (_port != null) throw StateError('识别线程已启动');
    _port = ReceivePort();
    _port!.listen((dynamic message) {
      final m = message as Map;
      switch (m['type']) {
        case 'ready':
          _commands = m['port'] as SendPort;
          _ready.complete();
        case 'segment':
          _events.add(
            AsrSegment(m['start'] as int, m['end'] as int, m['text'] as String),
          );
        case 'progress':
          _events.add(AsrProgress(m['read'] as int, m['available'] as int));
        case 'done':
          if (!_done.isCompleted) _done.complete();
        case 'error':
          final error = StateError(m['message'] as String);
          _failure = error;
          if (!_ready.isCompleted) _ready.completeError(error);
          _events.addError(error);
          // Completion always has a consumer, including startup failures.
          if (!_done.isCompleted) _done.complete();
        case 'closed':
          _events.close();
          _port?.close();
          if (!_closed.isCompleted) _closed.complete();
      }
    });
    _isolate = await Isolate.spawn(asrWorkerMain, [
      _port!.sendPort,
      modelDirectory,
      audioDirectory,
      resumeSample,
    ]);
    await _ready.future.timeout(const Duration(seconds: 60));
  }

  Future<void> finish() async {
    _commands?.send('finish');
    await _done.future.timeout(const Duration(minutes: 10));
    if (_failure != null) throw _failure!;
  }

  Future<void> dispose() async {
    _commands?.send('abort');
    if (_commands != null) {
      try {
        await _closed.future.timeout(const Duration(seconds: 10));
      } on TimeoutException {
        _isolate?.kill(priority: Isolate.immediate);
      }
    } else {
      _isolate?.kill(priority: Isolate.immediate);
    }
    _port?.close();
    if (!_events.isClosed) await _events.close();
  }
}
