sealed class AsrEvent {}

class AsrSegment extends AsrEvent {
  AsrSegment(this.startSample, this.endSample, this.text);
  final int startSample, endSample;
  final String text;
}

class AsrProgress extends AsrEvent {
  AsrProgress(this.readSamples, this.availableSamples);
  final int readSamples, availableSamples;
}
