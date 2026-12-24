package app.jarvis.hands.link

import android.app.Service
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.os.Binder
import android.os.DeadObjectException
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import app.jarvis.hands.IHands
import app.jarvis.hands.ISaid
import expo.modules.kotlin.Promise
import expo.modules.kotlin.exception.CodedException
import expo.modules.kotlin.functions.Queues
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.util.concurrent.atomic.AtomicBoolean

private const val HANDS = "app.jarvis.hands"

class Awake : Service() { override fun onBind(intent: Intent?): IBinder = Binder() }

/** The line to JARVIS Hands: one step out, one answer back. It is open only while there is something to say. */
class JarvisHandsModule : Module() {
  private val main = Handler(Looper.getMainLooper())
  private var hands: IHands? = null
  private var line: ServiceConnection? = null
  private val waiting = LinkedHashSet<Promise>()
  private val queued = ArrayList<Pair<String, Promise>>()
  private val context get() = appContext.reactContext!!.applicationContext

  /** Only the app signed with the same key as this one is Hands, whatever another app calls itself. */
  private fun real() = try { context.packageManager.getPackageInfo(HANDS, 0); context.packageManager.checkSignatures(HANDS, context.packageName) == PackageManager.SIGNATURE_MATCH } catch (_: PackageManager.NameNotFoundException) { false }

  override fun definition() = ModuleDefinition {
    Name("JarvisHands")
    AsyncFunction("here") { real() }
    AsyncFunction("ask") { step: String, promise: Promise -> say(step, promise) }.runOnQueue(Queues.MAIN)
    AsyncFunction("close") { hangUp() }.runOnQueue(Queues.MAIN)
    AsyncFunction("open") {
      val go = context.packageManager.getLaunchIntentForPackage(HANDS)
      if (go == null || !real()) false else { context.startActivity(go.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); true }
    }
    OnDestroy { main.post { hangUp() } }
  }

  private fun say(step: String, promise: Promise) {
    val to = hands
    if (to != null) return send(to, step, promise)
    queued += step to promise
    if (line != null) return
    val mine = object : ServiceConnection {
      override fun onServiceConnected(name: ComponentName?, binder: IBinder?) { hands = IHands.Stub.asInterface(binder); val all = queued.toList(); queued.clear(); all.forEach { (s, p) -> send(hands!!, s, p) } }
      override fun onServiceDisconnected(name: ComponentName?) = hangUp()
      override fun onNullBinding(name: ComponentName?) = hangUp()
    }
    line = mine
    val open = real() && try { context.bindService(Intent().setClassName(HANDS, "$HANDS.Door"), mine, Context.BIND_AUTO_CREATE) } catch (_: SecurityException) { false }
    if (!open) hangUp()
  }
  private fun send(to: IHands, step: String, promise: Promise) {
    waiting += promise
    val once = AtomicBoolean()
    try { to.ask(step, object : ISaid.Stub() { override fun said(answer: String?) { if (once.compareAndSet(false, true)) main.post { if (waiting.remove(promise)) promise.resolve(answer ?: "{}") } } }) }
    catch (_: DeadObjectException) { hangUp() }
  }
  private fun hangUp() {
    line?.let { try { context.unbindService(it) } catch (_: IllegalArgumentException) { } }
    line = null; hands = null
    val all = waiting.toList() + queued.map { it.second }; waiting.clear(); queued.clear()
    all.forEach { it.reject(CodedException("ERR_HANDS", "JARVIS Hands could not be reached.", null)) }
  }
}
