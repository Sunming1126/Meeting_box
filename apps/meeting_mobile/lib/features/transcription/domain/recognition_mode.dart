enum RecognitionMode { phone, box }

enum RecordingState { recording, processing, saved, interrupted, failed }

extension RecordingStateLabel on RecordingState {
  String get label => switch (this) {
    RecordingState.recording => '录音中',
    RecordingState.processing => '处理中',
    RecordingState.saved => '已保存',
    RecordingState.interrupted => '已中断，可恢复',
    RecordingState.failed => '处理失败',
  };
}
