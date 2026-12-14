import 'dart:async';
import 'dart:io';
import 'package:flutter/foundation.dart';
import '../../core/audio/native_audio_bridge.dart';
import '../../core/models/model_download_service.dart';
import '../../core/storage/app_database.dart';
import '../../features/meetings/data/local_meeting_repository.dart';
import '../../features/transcript/data/transcript_repository.dart';
import '../../features/transcription/data/phone_sensevoice_engine.dart';
import '../../features/transcription/domain/asr_event.dart';
import '../../features/transcription/domain/recognition_mode.dart';
import '../../features/summary/data/summary_repository.dart';

/// Owns one phone meeting; capture, transcription and pending summary are distinct.
class MeetingSessionCoordinator extends ChangeNotifier {
  MeetingSessionCoordinator(this.db, this.models);
  final AppDatabase db;
  final ModelDownloadService models;
  final Recorder recorder = Recorder();
  PhoneSenseVoiceEngine? _engine;
  StreamSubscription<AsrEvent>? _subscription;
  StreamSubscription<Uint8List>? _captureEvents;
  bool _starting = false;
  Future<void> _writes = Future.value();
  Object? _writeError;
  String? activeId;
  String message = '';
  bool processing = false, muted = false;
  int readSample = 0, availableSample = 0;
  bool get active => activeId != null;

  Future<String> begin(String title, {String ownerScope = 'local'}) async {
    if (active) throw StateError('请先结束当前会议');
    await models.ensureBundled();
    final meetings = LocalMeetingRepository(db);
    final meeting = await meetings.create(title, ownerScope: ownerScope);
    activeId = meeting.id;
    _starting = true;
    _writeError = null;
    notifyListeners();
    try {
      final path = await recorder.archivePath(meeting.id);
      await Directory(path).create(recursive: true);
      await meetings.setAudio(meeting.id, path);
      _captureEvents = recorder.audio.listen(
        (_) {},
        onError: (Object e) {
          _writeError = e;
          if (!_starting && !processing) unawaited(_interrupt(meeting.id, e));
        },
      );
      await recorder.startOffline(meeting.id);
      if (_writeError != null) throw _writeError!;
      await _startEngine(meeting.id, path, 0);
      if (_writeError != null) throw _writeError!;
      message = '正在手机本地识别，停顿后显示分段字幕';
      notifyListeners();
      return meeting.id;
    } catch (e) {
      await _failed(meeting.id, e);
      rethrow;
    } finally {
      _starting = false;
    }
  }

  Future<void> _startEngine(String id, String path, int resume) async {
    _writeError = null;
    _writes = Future.value();
    final engine = PhoneSenseVoiceEngine();
    _engine = engine;
    _subscription = engine.events.listen(
      (event) {
        if (event is AsrSegment) {
          _writes = _writes
              .then((_) async {
                await TranscriptRepository(
                  db,
                ).append(id, event.startSample, event.endSample, event.text);
                notifyListeners();
              })
              .catchError((Object e) {
                _writeError = e;
                message = '识别保存异常：$e';
                notifyListeners();
              });
        } else if (event is AsrProgress) {
          readSample = event.readSamples;
          availableSample = event.availableSamples;
          notifyListeners();
        }
      },
      onError: (Object e) {
        _writeError = e;
        message = '识别已中断，录音仍保留：$e';
        notifyListeners();
        if (!_starting && !processing) unawaited(_interrupt(id, e));
      },
    );
    await engine.start(models.directory.path, path, resumeSample: resume);
  }

  Future<void> stop() async {
    final id = activeId;
    if (id == null || processing) return;
    processing = true;
    notifyListeners();
    try {
      await recorder.stop();
      await LocalMeetingRepository(db).setState(id, RecordingState.processing);
      message = '录音已保存，正在识别最后片段';
      notifyListeners();
      await _engine!.finish();
      await _writes;
      if (_writeError != null) throw _writeError!;
      await _saved(id);
    } catch (e) {
      await _failed(id, e);
      rethrow;
    } finally {
      processing = false;
      notifyListeners();
    }
  }

  Future<void> recover(String id) async {
    if (active) throw StateError('请先结束当前会议');
    if (!await models.verify()) throw StateError('请先初始化离线模型');
    final meeting = (await LocalMeetingRepository(db).get(id))!;
    if (meeting.audioPath == null) throw StateError('没有可恢复的录音');
    activeId = id;
    processing = true;
    notifyListeners();
    try {
      await LocalMeetingRepository(db).setState(id, RecordingState.processing);
      await _startEngine(id, meeting.audioPath!, meeting.processedSamples);
      await _engine!.finish();
      await _writes;
      if (_writeError != null) throw _writeError!;
      await _saved(id);
    } catch (e) {
      await _failed(id, e);
      rethrow;
    } finally {
      processing = false;
      notifyListeners();
    }
  }

  Future<void> _saved(String id) async {
    await LocalMeetingRepository(db).setState(id, RecordingState.saved);
    if ((await TranscriptRepository(db).list(id)).isNotEmpty) {
      await SummaryRepository(db).request(id);
    }
    await _close();
    message = '会议已保存，连接盒子后生成总结';
  }

  Future<void> _failed(String id, Object error) async {
    try {
      await recorder.stop();
    } catch (_) {}
    await LocalMeetingRepository(
      db,
    ).setState(id, RecordingState.interrupted, error: '$error');
    await _close();
    message = '会议中断，已保留录音和已识别文字：$error';
    notifyListeners();
  }

  Future<void> _close() async {
    await _engine?.dispose();
    await _subscription?.cancel();
    await _writes;
    await _captureEvents?.cancel();
    _captureEvents = null;
    _engine = null;
    _subscription = null;
    activeId = null;
    muted = false;
  }

  Future<void> _interrupt(String id, Object error) async {
    if (activeId != id || processing) return;
    processing = true;
    try {
      await _failed(id, error);
    } finally {
      processing = false;
      notifyListeners();
    }
  }

  Future<void> toggleMute() async {
    await recorder.mute(!muted);
    muted = !muted;
    notifyListeners();
  }
}
