package cn.localmeeting.meeting_mobile.audio

import android.media.*
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.NoiseSuppressor

/** Owns the only physical microphone. Services and consumers never create their own AudioRecord. */
class AudioCaptureManager {
    private val recorder: AudioRecord
    private val suppressor: NoiseSuppressor?
    private val echo: AcousticEchoCanceler?
    var muted = false
        private set
    init {
        val minimum = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        require(minimum > 0) { "设备不支持16kHz录音" }
        recorder = AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, 16000,
            AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(minimum * 2, 64000))
        check(recorder.state == AudioRecord.STATE_INITIALIZED) { "麦克风初始化失败" }
        suppressor = runCatching { NoiseSuppressor.create(recorder.audioSessionId)?.also { it.enabled = true } }.getOrNull()
        echo = runCatching { AcousticEchoCanceler.create(recorder.audioSessionId)?.also { it.enabled = true } }.getOrNull()
        recorder.startRecording()
        check(recorder.recordingState == AudioRecord.RECORDSTATE_RECORDING) { "麦克风不可用" }
    }
    fun read(bytes: ByteArray, offset: Int): Int = if (muted) 0 else
        recorder.read(bytes, offset, bytes.size - offset, AudioRecord.READ_NON_BLOCKING)
    fun mute(value: Boolean) {
        if (value == muted) return
        if (value) recorder.stop() else recorder.startRecording()
        muted = value
    }
    fun close() {
        runCatching { recorder.stop() }
        suppressor?.release(); echo?.release(); recorder.release()
    }
}
