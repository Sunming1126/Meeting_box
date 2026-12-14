package cn.localmeeting.meeting_mobile

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.net.ConnectivityManager
import android.net.LinkAddress
import android.net.Network
import android.net.NetworkCapabilities
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import java.net.Inet4Address
import java.net.InetAddress
import java.net.DatagramSocket
import java.net.DatagramPacket
import java.net.SocketTimeoutException
import java.security.SecureRandom
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import cn.localmeeting.meeting_mobile.audio.RecordingService
import java.io.File

class MainActivity : FlutterActivity() {
    private var permissionResult: MethodChannel.Result? = null
    private var pendingShortFrames = false
    private var pendingOwner = "legacy"
    private var pendingArchiveId: String? = null
    private val remoteTracks = mutableMapOf<String, RemoteTrack>()
    private val playback = Handler(Looper.getMainLooper())
    private var previousAudioMode: Int? = null

    private fun broadcastAddress(link: LinkAddress): InetAddress? {
        val address = link.address as? Inet4Address ?: return null
        if (link.prefixLength !in 1..30) return null
        val bytes = address.address
        for (i in bytes.indices) {
            val hostBits = (8 * (i + 1) - link.prefixLength).coerceIn(0, 8)
            bytes[i] = (bytes[i].toInt() or ((1 shl hostBits) - 1)).toByte()
        }
        return InetAddress.getByAddress(bytes)
    }

    private fun findBoxes(network: Network, links: List<LinkAddress>): List<String> {
        val results = linkedSetOf<String>()
        val nonce = ByteArray(16).also { SecureRandom().nextBytes(it) }
        val request = "RKBOX?1:".encodeToByteArray() + nonce + ByteArray(2)
        val replyPrefix = "RKBOX!1:".encodeToByteArray() + nonce
        val destinations = links.mapNotNull(::broadcastAddress).toSet()
        if (destinations.isEmpty()) return emptyList()
        DatagramSocket().use { socket ->
            network.bindSocket(socket)
            socket.broadcast = true
            socket.soTimeout = 180
            val deadline = SystemClock.elapsedRealtime() + 550
            repeat(2) {
                for (destination in destinations) {
                    socket.send(DatagramPacket(request, request.size, destination, 8092))
                }
                do {
                    val reply = DatagramPacket(ByteArray(64), 64)
                    try {
                        socket.receive(reply)
                    } catch (_: SocketTimeoutException) {
                        break
                    }
                    if (reply.port != 8092 || reply.length != 26 ||
                        !reply.data.copyOfRange(0, 24).contentEquals(replyPrefix)) continue
                    val port = ((reply.data[24].toInt() and 255) shl 8) or (reply.data[25].toInt() and 255)
                    if (port != 0) results.add("http://${reply.address.hostAddress}:$port")
                } while (SystemClock.elapsedRealtime() < deadline)
                if (results.isNotEmpty() || SystemClock.elapsedRealtime() >= deadline) return results.toList()
            }
        }
        return results.toList()
    }
    private var changedCommunicationDevice = false
    private var previousSpeakerphone: Boolean? = null

    @Suppress("DEPRECATION")
    private fun startGroupOutput(manager: AudioManager) {
        if (previousAudioMode != null) return
        previousAudioMode = manager.mode
        manager.mode = AudioManager.MODE_IN_COMMUNICATION
        val externalTypes = setOf(
            AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_WIRED_HEADPHONES,
            AudioDeviceInfo.TYPE_USB_HEADSET, AudioDeviceInfo.TYPE_BLUETOOTH_SCO,
            AudioDeviceInfo.TYPE_BLE_HEADSET, AudioDeviceInfo.TYPE_HEARING_AID
        )
        if (Build.VERSION.SDK_INT >= 31) {
            val available = manager.availableCommunicationDevices
            val target = manager.communicationDevice?.takeIf { it.type in externalTypes }
                ?: available.firstOrNull { it.type in externalTypes }
                ?: available.firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER }
            if (target != null) changedCommunicationDevice = manager.setCommunicationDevice(target)
        } else if (manager.getDevices(AudioManager.GET_DEVICES_OUTPUTS).none { it.type in externalTypes }) {
            previousSpeakerphone = manager.isSpeakerphoneOn
            manager.isSpeakerphoneOn = true
        }
    }

    private class AudioFrame(val pcm: ByteArray, val queuedAt: Long = SystemClock.elapsedRealtime(), var offset: Int = 0)
    private class RemoteTrack(val player: AudioTrack) {
        val pending = ArrayDeque<AudioFrame>()
    }

    private val drainPlayback = object : Runnable {
        override fun run() {
            var hasPending = false
            for (track in remoteTracks.values) {
                while (track.pending.isNotEmpty()) {
                    val frame = track.pending.first()
                    val maxAge = if (frame.pcm.size <= 3200) 250 else 1500
                    if (SystemClock.elapsedRealtime() - frame.queuedAt > maxAge) {
                        track.pending.removeFirst()
                        continue
                    }
                    val written = track.player.write(frame.pcm, frame.offset, frame.pcm.size - frame.offset, AudioTrack.WRITE_NON_BLOCKING)
                    if (written < 0) {
                        track.pending.removeFirst()
                        continue
                    }
                    frame.offset += written
                    if (frame.offset == frame.pcm.size) {
                        track.pending.removeFirst()
                    } else {
                        hasPending = true
                        break
                    }
                }
            }
            if (hasPending) playback.postDelayed(this, 10)
        }
    }

    private fun playGroupAudio(account: String, pcm: ByteArray) {
        val track = remoteTracks.getOrPut(account) {
            val manager = getSystemService(AudioManager::class.java)
            startGroupOutput(manager)
            val minimum = AudioTrack.getMinBufferSize(16000, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
            val buffer = maxOf(minimum, if (pcm.size <= 3200) 4800 else 32000)
            val player = AudioTrack.Builder()
                .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                .setAudioFormat(AudioFormat.Builder().setSampleRate(16000)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                .setBufferSizeInBytes(buffer)
                .setTransferMode(AudioTrack.MODE_STREAM)
                .build()
            if (Build.VERSION.SDK_INT >= 31 && pcm.size <= 3200) {
                player.startThresholdInFrames = minOf(player.bufferCapacityInFrames, 800)
            }
            player.play()
            RemoteTrack(player)
        }
        if (track.pending.size >= 8) track.pending.removeFirst()
        track.pending.addLast(AudioFrame(pcm))
        playback.removeCallbacks(drainPlayback)
        drainPlayback.run()
    }

    @Suppress("DEPRECATION")
    private fun stopGroupAudio() {
        playback.removeCallbacks(drainPlayback)
        for (track in remoteTracks.values) track.player.release()
        remoteTracks.clear()
        previousAudioMode?.let {
            val manager = getSystemService(AudioManager::class.java)
            if (Build.VERSION.SDK_INT >= 31 && changedCommunicationDevice) manager.clearCommunicationDevice()
            previousSpeakerphone?.let { previous -> manager.isSpeakerphoneOn = previous }
            manager.mode = it
        }
        changedCommunicationDevice = false
        previousSpeakerphone = null
        previousAudioMode = null
    }

    override fun onDestroy() {
        stopGroupAudio()
        super.onDestroy()
    }
    override fun configureFlutterEngine(engine: FlutterEngine) {
        super.configureFlutterEngine(engine)
        EventChannel(engine.dartExecutor.binaryMessenger, "localmeeting/audio").setStreamHandler(object : EventChannel.StreamHandler {
            override fun onListen(arguments: Any?, sink: EventChannel.EventSink) { RecordingService.sink = sink }
            override fun onCancel(arguments: Any?) { RecordingService.sink = null }
        })
        MethodChannel(engine.dartExecutor.binaryMessenger, "localmeeting/device").setMethodCallHandler { call, result ->
            val prefs = getSharedPreferences("box", MODE_PRIVATE)
            when (call.method) {
                "installBundledAsr" -> {
                    val directory = call.argument<String>("directory") ?: ""
                    Thread {
                        try {
                            cn.localmeeting.meeting_mobile.models.BundledModelInstaller.install(applicationContext, directory)
                            runOnUiThread { result.success(null) }
                        } catch (e: Exception) {
                            runOnUiThread { result.error("MODEL", "内置模型初始化失败：${e.message}", null) }
                        }
                    }.start()
                }
                "settings" -> result.success(mapOf(
                    "base" to prefs.getString("base", ""), "files" to filesDir.absolutePath,
                    "account" to prefs.getString("account", ""), "sessionToken" to prefs.getString("sessionToken", "")
                ))
                "save" -> { prefs.edit().putString("base", call.argument<String>("base")).remove("token").apply(); result.success(null) }
                "saveAccount" -> {
                    prefs.edit().putString("account", call.argument<String>("account"))
                        .putString("sessionToken", call.argument<String>("token")).apply()
                    result.success(null)
                }
                "mute" -> try {
                    checkNotNull(RecordingService.instance).setMicMuted(call.arguments == true)
                    result.success(null)
                } catch (e: Exception) {
                    result.error("MIC", "无法切换麦克风：${e.message}", null)
                }
                "discover" -> {
                    val cm = getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager
                    val wifi = cm.allNetworks.firstOrNull { cm.getNetworkCapabilities(it)?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true }
                    // Use the local Wi-Fi even when Android prefers mobile data because the hotspot is offline.
                    cm.bindProcessToNetwork(wifi)
                    val endpoints = wifi?.let { network -> cm.getLinkProperties(network)?.routes?.mapNotNull { route ->
                        val gateway = route.gateway
                        if (gateway is Inet4Address && !gateway.isAnyLocalAddress) "http://${gateway.hostAddress}:8091" else null
                    } } ?: emptyList()
                    if (wifi == null) {
                        result.success(endpoints.distinct())
                    } else {
                        val links = cm.getLinkProperties(wifi)?.linkAddresses.orEmpty()
                        Thread {
                            val boxes = runCatching { findBoxes(wifi, links) }.getOrDefault(emptyList())
                            runOnUiThread { result.success((boxes + endpoints).distinct()) }
                        }.start()
                    }
                }
                "start" -> {
                    val shortFrames = call.argument<Boolean>("shortFrames") == true
                    val owner = call.argument<String>("owner") ?: "legacy"
                    val archiveId = call.argument<String>("archiveId")
                    if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                        if (permissionResult != null) { result.error("MIC", "正在请求麦克风权限", null); return@setMethodCallHandler }
                        permissionResult = result
                        pendingShortFrames = shortFrames
                        pendingOwner = owner
                        pendingArchiveId = archiveId
                        requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 10)
                    } else startCapture(result, shortFrames, owner, archiveId)
                }
                "archivePath" -> {
                    val id = call.argument<String>("meetingId") ?: ""
                    if (!id.matches(Regex("[a-f0-9]{32}"))) result.error("PATH", "无效会议标识", null)
                    else result.success(File(filesDir, "offline_audio/$id").also { it.mkdirs() }.absolutePath)
                }
                "stop" -> {
                    val owner = call.argument<String>("owner") ?: "legacy"
                    try {
                        val service = RecordingService.instance
                        if (service != null && service.removeOwner(owner)) {
                            service.stopCapture(); stopService(Intent(this, RecordingService::class.java))
                        }
                        result.success(null)
                    } catch (e: Exception) { result.error("MIC", "保存录音失败：${e.message}", null) }
                }
                "playGroupAudio" -> try {
                    playGroupAudio(checkNotNull(call.argument<String>("account")), checkNotNull(call.argument<ByteArray>("pcm")))
                    result.success(null)
                } catch (e: Exception) {
                    result.error("PLAYBACK", e.message, null)
                }
                "stopGroupAudio" -> { stopGroupAudio(); result.success(null) }
                else -> result.notImplemented()
            }
        }
    }
    private fun startCapture(result: MethodChannel.Result, shortFrames: Boolean, owner: String, archiveId: String?) {
        try {
            RecordingService.instance?.let { service ->
                service.addOwner(owner, archiveId, shortFrames); result.success(null); return
            }
            check(RecordingService.startResult == null) { "正在初始化录音，请稍后重试" }
            RecordingService.startResult = result
            RecordingService.frameBytes = if (shortFrames) 1600 else 32000
            RecordingService.initialOwner = owner
            RecordingService.initialArchiveId = archiveId
            val intent = Intent(this, RecordingService::class.java)
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
        } catch (e: Exception) {
            if (RecordingService.startResult === result) RecordingService.startResult = null
            result.error("MIC", "无法开始录音：${e.message}", null)
        }
    }
    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 10) {
            val result = permissionResult ?: return
            permissionResult = null
            if (grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED) startCapture(result, pendingShortFrames, pendingOwner, pendingArchiveId)
            else result.error("PERMISSION", "需要允许麦克风权限才能录制会议。", null)
        }
    }
}
