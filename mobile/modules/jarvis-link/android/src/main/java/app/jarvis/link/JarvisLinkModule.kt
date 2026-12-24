package app.jarvis.link

import android.net.Uri
import computer.iroh.Connection
import computer.iroh.Endpoint
import computer.iroh.EndpointAddr
import computer.iroh.EndpointId
import computer.iroh.EndpointOptions
import computer.iroh.EndpointTicket
import computer.iroh.IrohAndroid
import expo.modules.kotlin.exception.CodedException
import expo.modules.kotlin.exception.Exceptions
import expo.modules.kotlin.functions.Coroutine
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.ByteArrayOutputStream
import java.util.concurrent.ConcurrentHashMap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.job
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

private const val LINE_MOST = 8 * 1024 * 1024
private const val PIECE = 64 * 1024

class LinkException(message: String, cause: Throwable? = null) : CodedException("ERR_LINK", message, cause)

/** The link to the owner's computer: one encrypted connection, one stream for each request, answered line by line
 *  (the other end is jcc/phone_link.py). */
class JarvisLinkModule : Module() {
  private val alpn = "jarvis/phone/1".toByteArray()
  private val lock = Mutex()
  private var endpoint: Endpoint? = null
  private var secret: ByteArray? = null
  private var connection: Connection? = null
  private var peer = ""
  private val running = ConcurrentHashMap<String, Job>()

  override fun definition() = ModuleDefinition {
    Name("JarvisLink")
    Events("onLine")

    AsyncFunction("open") Coroutine { key: ByteArray ->
      withContext(Dispatchers.IO) { lock.withLock { end(key).id().toString() } }
    }

    AsyncFunction("ask") Coroutine { req: String, to: String, where: String, header: String, files: List<String> ->
      withContext(Dispatchers.IO) {
        running[req] = currentCoroutineContext().job
        try {
          exchange(req, to, where, header.toByteArray(), files)
        } finally {
          running.remove(req)
        }
      }
    }

    AsyncFunction("cancel") { req: String -> running.remove(req)?.cancel() }

    AsyncFunction("path") {
      val on = connection?.takeIf { it.closeReason() == null }?.paths()?.firstOrNull { it.isSelected }
      if (on == null) "" else if (on.isRelay) "relay" else "direct"
    }

    AsyncFunction("close") Coroutine { -> withContext(Dispatchers.IO) { lock.withLock { shut() } } }

    OnDestroy { running.values.forEach { it.cancel() } }
  }

  private suspend fun end(key: ByteArray): Endpoint {
    val now = endpoint
    if (now != null && !now.isClosed() && secret?.contentEquals(key) == true) return now
    shut()
    val context = appContext.reactContext ?: throw Exceptions.ReactContextLost()
    IrohAndroid.installAndroidContext(context.applicationContext)
    val made = Endpoint.bind(EndpointOptions(secretKey = key))
    endpoint = made
    secret = key
    return made
  }

  private suspend fun shut() {
    val had = endpoint
    connection?.runCatching { close(0L, ByteArray(0)) }
    connection = null
    endpoint = null
    // Saying goodbye may wait on a network that is gone: it is given a moment, not more.
    if (had != null) withTimeoutOrNull(1500) { runCatching { had.shutdown() } }
  }

  private suspend fun connected(to: String, where: String): Connection = lock.withLock {
    val now = connection
    if (now != null && peer == to && now.closeReason() == null) return@withLock now
    val from = endpoint ?: throw LinkException("The link is not open.")
    val ident = EndpointId.fromString(to)
    val known = where.takeIf { it.isNotEmpty() }?.let { runCatching { EndpointTicket.fromString(it).endpointAddr() }.getOrNull() }
    val made = (if (known != null && known.id().toString() == ident.toString()) dial(from, known, 6000) else null)
      ?: dial(from, EndpointAddr(ident, null, listOf()), 14000)
      ?: throw LinkException("Your computer did not answer.")
    connection = made
    peer = to
    made
  }

  private suspend fun dial(from: Endpoint, to: EndpointAddr, most: Long): Connection? =
    withTimeoutOrNull(most) {
      try {
        from.connect(to, alpn)
      } catch (problem: kotlinx.coroutines.CancellationException) {
        throw problem
      } catch (problem: Exception) {
        null
      }
    }

  private suspend fun exchange(req: String, to: String, where: String, header: ByteArray, files: List<String>) {
    val link = connected(to, where)
    val stream = try {
      withTimeoutOrNull(12000) { link.openBi() } ?: throw LinkException("Your computer did not answer.")
    } catch (problem: LinkException) {
      forget(link)
      throw problem
    } catch (problem: kotlinx.coroutines.CancellationException) {
      throw problem
    } catch (problem: Exception) {
      forget(link)
      throw LinkException("The connection to your computer was lost.", problem)
    }
    val send = stream.send()
    val receive = stream.recv()
    try {
      val size = header.size
      send.writeAll(byteArrayOf((size ushr 24).toByte(), (size ushr 16).toByte(), (size ushr 8).toByte(), size.toByte()) + header)
      files.forEach { from ->
        val resolver = (appContext.reactContext ?: throw Exceptions.ReactContextLost()).contentResolver
        (resolver.openInputStream(Uri.parse(from)) ?: throw LinkException("A file could not be read.")).use { input ->
          val piece = ByteArray(PIECE)
          while (true) {
            val got = input.read(piece)
            if (got < 0) break
            if (got > 0) send.writeAll(piece.copyOf(got))
          }
        }
      }
      send.finish()
      val line = ByteArrayOutputStream()
      while (true) {
        currentCoroutineContext().ensureActive()
        val piece = receive.read(PIECE.toUInt())
        if (piece.isEmpty()) break
        var from = 0
        for (i in piece.indices) {
          if (piece[i] == 10.toByte()) {
            line.write(piece, from, i - from)
            sendEvent("onLine", mapOf("req" to req, "line" to line.toString("UTF-8")))
            line.reset()
            from = i + 1
          }
        }
        line.write(piece, from, piece.size - from)
        if (line.size() > LINE_MOST) throw LinkException("Your computer sent more than this app can read.")
      }
      sendEvent("onLine", mapOf("req" to req, "line" to ""))      // (over: nothing more comes)
    } catch (problem: kotlinx.coroutines.CancellationException) {
      kotlinx.coroutines.withContext(kotlinx.coroutines.NonCancellable) {
        withTimeoutOrNull(1000) { runCatching { receive.stop(0uL) } }
      }
      throw problem
    } catch (problem: CodedException) {
      throw problem
    } catch (problem: Exception) {
      if (link.closeReason() != null) forget(link)
      throw LinkException("The connection to your computer was lost.", problem)
    }
  }

  private suspend fun forget(link: Connection) = lock.withLock {
    if (connection === link) connection = null
    runCatching { link.close(0L, ByteArray(0)) }
    Unit
  }
}
