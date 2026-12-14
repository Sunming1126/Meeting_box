package cn.localmeeting.meeting_mobile.audio

import java.io.File
import java.io.FileOutputStream
import org.json.JSONArray
import org.json.JSONObject

/** Durable PCM is written before Flutter sees a frame. No transcript text is logged. */
class AudioChunkWriter(private val directory: File) {
    private val chunks = JSONArray()
    private val events = JSONArray()
    private var index = 0
    private var chunkBytes = 0L
    private var totalBytes = 0L
    private var output: FileOutputStream? = null
    private var lastCheckpoint = 0L
    init {
        directory.mkdirs()
        check(directory.listFiles()?.none { it.extension == "pcm" } != false) { "不能覆盖已存在的录音" }
        checkpoint(false)
    }
    fun write(bytes: ByteArray) {
        require(bytes.size % 2 == 0)
        check(totalBytes + bytes.size <= 16000L * 2 * 6 * 3600) { "录音达到6小时上限，已保存现有内容" }
        var offset = 0
        while (offset < bytes.size) {
            if (output == null) output = FileOutputStream(File(directory, "%06d.pcm".format(index)))
            val count = minOf(bytes.size - offset, (960000L - chunkBytes).toInt())
            output!!.write(bytes, offset, count)
            offset += count; chunkBytes += count; totalBytes += count
            if (chunkBytes == 960000L) {
                output!!.fd.sync(); output!!.close(); output = null
                chunks.put(JSONObject().put("file", "%06d.pcm".format(index)).put("samples", chunkBytes / 2))
                index++; chunkBytes = 0
            }
        }
        if (totalBytes - lastCheckpoint >= 32000) {
            output?.fd?.sync(); checkpoint(false); lastCheckpoint = totalBytes
        }
    }
    fun markMute(muted: Boolean) {
        events.put(JSONObject().put("muted", muted).put("sample", totalBytes / 2).put("wallTimeMs", System.currentTimeMillis()))
        checkpoint(false)
    }
    private fun checkpoint(complete: Boolean) {
        val json = JSONObject().put("sampleRate", 16000).put("channels", 1).put("format", "pcm16le")
            .put("totalSamples", totalBytes / 2).put("complete", complete)
            .put("chunks", chunks).put("activeFile", if (chunkBytes > 0) "%06d.pcm".format(index) else JSONObject.NULL)
            .put("events", events)
        val temporary = File(directory, "manifest.json.part")
        FileOutputStream(temporary).use { stream -> stream.write(json.toString().toByteArray(Charsets.UTF_8)); stream.fd.sync() }
        check(temporary.renameTo(File(directory, "manifest.json"))) { "无法保存录音索引" }
    }
    fun close() {
        output?.let { stream -> stream.fd.sync(); stream.close() }; output = null
        if (chunkBytes > 0) {
            chunks.put(JSONObject().put("file", "%06d.pcm".format(index)).put("samples", chunkBytes / 2))
            index++; chunkBytes = 0
        }
        checkpoint(true)
    }
}
