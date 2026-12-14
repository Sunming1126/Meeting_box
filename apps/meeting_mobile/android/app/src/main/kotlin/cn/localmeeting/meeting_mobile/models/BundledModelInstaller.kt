package cn.localmeeting.meeting_mobile.models

import android.content.Context
import org.json.JSONArray
import java.io.File
import java.security.MessageDigest

/** Streams APK assets to private storage off the UI thread; publishes only verified files. */
object BundledModelInstaller {
    @Synchronized
    fun install(context: Context, directory: String) {
        val target = File(directory).canonicalFile
        require(target.path.startsWith(context.filesDir.canonicalPath + File.separator)) { "Invalid model directory" }
        target.mkdirs()
        val manifest = JSONArray(context.assets.open("mobile_asr/manifest.json").bufferedReader().use { it.readText() })
        for (i in 0 until manifest.length()) {
            val entry = manifest.getJSONObject(i)
            val name = entry.getString("name")
            require(name.matches(Regex("[a-zA-Z0-9_.-]+")))
            val size = entry.getLong("bytes")
            val hash = entry.getString("sha256")
            val file = File(target, name)
            if (valid(file, size, hash)) continue
            val part = File(target, "$name.bundled-part")
            try {
                context.assets.open("mobile_asr/$name").use { input ->
                    part.outputStream().use { output -> input.copyTo(output, 1024 * 1024) }
                }
                check(valid(part, size, hash)) { "Bundled model checksum failed: $name" }
                check(part.renameTo(file)) { "Cannot publish bundled model: $name" }
            } finally { part.delete() }
        }
    }
    private fun valid(file: File, size: Long, hash: String): Boolean {
        if (!file.isFile || file.length() != size) return false
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buffer = ByteArray(1024 * 1024)
            while (true) {
                val n = input.read(buffer)
                if (n < 0) break
                digest.update(buffer, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it.toInt() and 255) } == hash
    }
}
