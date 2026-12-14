class MeetingRequestError implements Exception {
  MeetingRequestError(this.status, this.message);
  final int status;
  final String message;
  @override
  String toString() => message;
}
