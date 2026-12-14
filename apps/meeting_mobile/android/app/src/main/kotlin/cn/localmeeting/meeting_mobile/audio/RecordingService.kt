package cn.localmeeting.meeting_mobile.audio

import android.app.*
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.*
import cn.localmeeting.meeting_mobile.MainActivity
import cn.localmeeting.meeting_mobile.R
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import java.io.File

class RecordingService : Service() {
    companion object {
        var sink: EventChannel.EventSink? = null
        var startResult: MethodChannel.Result? = null
        var instance: RecordingService? = null
        var frameBytes = 32000
        var initialOwner = "legacy"
        var initialArchiveId: String? = null
    }
    @Volatile private var running = false
    private val captureLock = Any()
    private var capture: AudioCaptureManager? = null
    private var writer: AudioChunkWriter? = null
    private var archiveOwner: String? = null
    private val owners = mutableSetOf<String>()
    private var worker: Thread? = null
    private var wake: PowerManager.WakeLock? = null
    private val main = Handler(Looper.getMainLooper())
    override fun onBind(intent: Intent?) = null
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int = START_NOT_STICKY

    fun addOwner(owner: String, archiveId: String?, shortFrames: Boolean) = synchronized(captureLock) {
        if (archiveId != null) {
            require(archiveId.matches(Regex("[a-f0-9]{32}"))) { "录音标识无效" }
            check(archiveOwner == null || archiveOwner == owner) { "另一场会议正在保存录音" }
            if (writer == null) {
                writer = AudioChunkWriter(File(filesDir, "offline_audio/$archiveId"))
                archiveOwner = owner
            }
        }
        owners.add(owner)
        if (shortFrames) frameBytes = 1600
    }
    fun removeOwner(owner: String): Boolean = synchronized(captureLock) {
        if (archiveOwner == owner) {
            writer?.close(); writer = null; archiveOwner = null
        }
        owners.remove(owner)
        owners.isEmpty()
    }
    override fun onCreate() {
        super.onCreate(); instance = this
        try {
            val manager = getSystemService(NotificationManager::class.java)
            if (Build.VERSION.SDK_INT >= 26) manager.createNotificationChannel(NotificationChannel("recording", "会议录音", NotificationManager.IMPORTANCE_LOW))
            val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            val builder = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, "recording") else Notification.Builder(this)
            val notification = builder.setContentTitle("盒子会议正在录音").setContentText("点击返回会议；结束录音请在 App 中操作。")
                .setSmallIcon(R.drawable.ic_meeting).setContentIntent(open).setOngoing(true).build()
            if (Build.VERSION.SDK_INT >= 29) startForeground(1, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE) else startForeground(1, notification)
            capture = AudioCaptureManager()
            addOwner(initialOwner, initialArchiveId, frameBytes <= 1600)
            wake = (getSystemService(POWER_SERVICE) as PowerManager).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "meeting:recording").also { it.acquire(6 * 60 * 60 * 1000L) }
            running = true
            worker = Thread {
                var block = ByteArray(frameBytes)
                var used = 0
                try {
                    while (running) {
                        val count = synchronized(captureLock) {
                            if (!running) 0 else capture!!.read(block, used).also { count ->
                                if (count > 0) writer?.write(block.copyOfRange(used, used + count))
                            }
                        }
                        if (count < 0) { if (running) throw IllegalStateException("麦克风读取中断 ($count)") else break }
                        if (count == 0) { Thread.sleep(10); continue }
                        used += count
                        if (used == block.size) {
                            emit(block.copyOf()); used = 0
                            if (frameBytes != block.size) block = ByteArray(frameBytes)
                        }
                    }
                    if (used > 0) emit(block.copyOf(used - used % 2))
                } catch (_: Exception) {
                    main.post { sink?.error("MIC", "录音中断，已保存现有音频，请检查空间和麦克风。", null); stopSelf() }
                }
            }.also { it.start() }
            startResult?.success(null); startResult = null
        } catch (e: Exception) {
            startResult?.error("MIC", e.message, null); startResult = null; stopSelf()
        }
    }
    private fun emit(bytes: ByteArray) {
        main.post { sink?.success(bytes) }
    }
    fun setMicMuted(value: Boolean) = synchronized(captureLock) {
        check(running) { "会议录音未启动" }
        capture?.mute(value); writer?.markMute(value)
    }
    fun stopCapture() {
        synchronized(captureLock) { running = false; runCatching { capture?.mute(true) } }
        worker?.join(2000); worker = null
        synchronized(captureLock) {
            try { writer?.close() } finally {
                writer = null; archiveOwner = null; owners.clear()
                capture?.close(); capture = null
                if (wake?.isHeld == true) wake?.release(); wake = null
            }
        }
    }
    override fun onTaskRemoved(rootIntent: Intent?) { stopCapture(); stopSelf(); super.onTaskRemoved(rootIntent) }
    override fun onDestroy() { stopCapture(); instance = null; super.onDestroy() }
}
