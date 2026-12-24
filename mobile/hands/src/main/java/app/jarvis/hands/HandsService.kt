package app.jarvis.hands

import android.accessibilityservice.AccessibilityService
import android.app.KeyguardManager
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.ServiceConnection
import android.graphics.Rect
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction
import android.view.accessibility.AccessibilityWindowInfo
import org.json.JSONObject

/** Reads and presses, one step at a time and only during a task. Between tasks it looks at nothing. */
class HandsService : AccessibilityService() {
  companion object { @Volatile var now: HandsService? = null; private const val QUIET = 180_000L }

  private class Stopped(val why: String) : Exception()
  private class Refused(val why: String) : Exception()
  /** Something on the screen that was given a number. Only these can be pressed, and only while they still say the same. */
  private class Held(val node: AccessibilityNodeInfo, val label: String, val field: Boolean, val list: Boolean = false, val web: Boolean = false, val bar: Boolean = false, val tab: Boolean = false, val row: Boolean = false)
  private class Task(val owner: String, val ai: String) {       // (owner: what the owner wrote, not what the AI made of it)
    val yes = HashSet<String>(); val read = HashSet<String>(); var held = HashMap<Int, Held>()
    var pack = ""; var typed = false; var place = false; var agreed = ""; var webbed = false; val polls = HashSet<String>(); val sites = HashMap<String, Boolean>(); var secret = false; var priced = false
    @Volatile var stopped: String? = null
  }

  private lateinit var worker: Handler
  private val main = Handler(Looper.getMainLooper())
  private lateinit var overlay: Overlay
  @Volatile private var task: Task? = null
  @Volatile private var moved = 0L
  private var awake: ServiceConnection? = null
  private val tooQuiet = Runnable { stop("Nothing happened for a while") }
  private val dark = object : BroadcastReceiver() { override fun onReceive(c: Context?, i: Intent?) { stop("The screen was turned off") } }

  override fun onServiceConnected() {
    worker = Handler(HandlerThread("hands").apply { start() }.looper)
    overlay = Overlay(this) { stop("You stopped it") }
    registerReceiver(dark, IntentFilter(Intent.ACTION_SCREEN_OFF))
    now = this
  }
  override fun onAccessibilityEvent(event: AccessibilityEvent?) { if (task != null) moved = SystemClock.uptimeMillis() }
  override fun onInterrupt() {}
  override fun onUnbind(intent: Intent?): Boolean {
    if (now === this) { now = null; stop("Hands was switched off"); try { unregisterReceiver(dark) } catch (_: Exception) { }; worker.looper.quitSafely() }
    return super.onUnbind(intent)
  }
  override fun onConfigurationChanged(config: android.content.res.Configuration) { super.onConfigurationChanged(config); overlay.again() }

  fun stop(why: String) {
    val was = task ?: return
    was.stopped = was.stopped ?: why
    task = null
    overlay.letGo()
    main.post { overlay.hide(); main.removeCallbacks(tooQuiet); letSleep() }
  }

  fun take(step: JSONObject, answer: (JSONObject) -> Unit) {
    if (step.optString("do") == "state") return answer(JSONObject().put("on", true))
    if (step.optString("do") == "off") { answer(JSONObject().put("done", true)); stop("Hands was switched off"); return main.post { disableSelf() }.let {} }
    // (a clock for the app that asked: its own stands still while it is behind the one Hands works in)
    if (step.optString("do") == "tick") { main.postDelayed({ answer(JSONObject().put("tick", true)) }, step.optLong("ms").coerceIn(0, 120_000)); return }
    if (step.optString("do") == "stop") { stop("You stopped it"); return answer(JSONObject().put("done", true)) }
    if (step.optString("do") == "begin") stop("A new task began")       // (also when the old one still waits for an answer)
    worker.post {
      main.removeCallbacks(tooQuiet)
      val mine = task
      answer(try { act(step) } catch (x: Stopped) { JSONObject().put("stopped", x.why) } catch (x: Refused) { JSONObject().put("refused", x.why) }
        catch (_: Exception) { mine?.stopped?.let { JSONObject().put("stopped", it) } ?: JSONObject().put("refused", "That did not work. Look again.") })
      if (task != null) main.postDelayed(tooQuiet, QUIET)
    }
  }

  private fun act(step: JSONObject): JSONObject {
    val what = step.optString("do")
    if (what == "begin") return begin(step)
    val t = task ?: throw Stopped("The task is over")
    if (what == "end") { val ai = task?.ai ?: "The AI"; val say = step.optString("say").take(300); task = null; main.post { overlay.done(if (step.optBoolean("failed")) "JARVIS stopped" else "$ai says", say); letSleep() }; return JSONObject().put("done", true) }
    if (locked()) { stop("The phone is locked"); throw Stopped("The phone is locked") }
    when (what) {
      "open" -> openApp(t, step.optString("app"))
      "look" -> {}
      "wait" -> { say("Waiting"); pause(t, step.optInt("seconds", 2).coerceIn(1, 8) * 1000L) }
      "press" -> press(t, step.optInt("at", -1), step.optString("says"))
      "type" -> type(t, step.optInt("at", -1), step.optString("text"))
      "enter" -> enter(t, step.optInt("at", -1), step.optString("says"))
      "scroll" -> scroll(t, step.optInt("at", -1), step.optString("way") == "back")
      "back" -> { inFront(t); if (top()?.let { packOf(it) } != t.pack) throw Refused("Another app is in use now. Open the one the task needs."); say("Going back"); check(t); performGlobalAction(GLOBAL_ACTION_BACK) }
      "yours" -> yours(t, step.optString("why").take(200).let { if (it.isBlank()) "The next part is yours." else "The AI says: ${Gate.brief(it)}" })
      else -> throw Refused("There is no such step.")
    }
    settle(t)
    return look(t).also { check(t) }
  }

  private fun begin(step: JSONObject): JSONObject {
    if (locked()) throw Refused("The phone is locked. Its owner has to unlock it first.")
    val t = Task(step.optString("said").take(4000), step.optString("ai").take(40).ifEmpty { "the AI you chose" })
    if (t.owner.isBlank()) throw Refused("There is no task.")
    task = t
    stayAwake()
    main.post { overlay.show("Starting") }
    return JSONObject().put("done", true)
  }

  private fun openApp(t: Task, name: String) {
    val wanted = Gate.plain(name).ifEmpty { throw Refused("Say which app.") }
    val all = packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0).map { it.activityInfo.packageName to it.loadLabel(packageManager).toString() }.distinct()
    val app = all.firstOrNull { Gate.plain(it.second) == wanted } ?: all.filter { Gate.plain(it.second).contains(wanted) || wanted.contains(Gate.plain(it.second)) }.minByOrNull { it.second.length }
      ?: throw Refused("There is no app called ${name.take(40)} on this device.")
    val (pack, label) = app
    if (Gate.shut(pack, label)) throw Refused("$label is one of the apps you never use: it holds money, passwords or the device's own safety. Its owner has to do that part.")
    if (pack !in t.yes) {
      if (!ask(t, "Let JARVIS use $label?", "You asked: ${Gate.brief(t.owner)}\n\nThe words on its screen go to ${t.ai} while it works. It asks again before anything is sent.", "Yes, use it")) throw Refused("The owner said no to $label. Do not ask again.")
      t.yes += pack
    }
    say("Opening $label")
    t.pack = pack
    if (top()?.let { packOf(it) } != pack) {
      startActivity((packageManager.getLaunchIntentForPackage(pack) ?: throw Refused("$label could not be opened.")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
      val until = SystemClock.uptimeMillis() + 8000
      while (SystemClock.uptimeMillis() < until && top()?.let { packOf(it) } != pack) pause(t, 150)
    }
  }

  private fun press(t: Task, at: Int, says: String) {
    val it = still(t, at)
    if (it.field || it.list) throw Refused(if (it.field) "That is a place to type. Use type." else "That is a list. Use scroll.")
    val app = nameOf(t.pack); val button = shown(it.label)
    when (Gate.press(it.label, it.node.viewIdResourceName ?: "", says, t.priced, t.typed || t.place, english(), it.node.isCheckable, Gate.calls(t.pack), it.tab, t.pack in t.polls, it.row)) {
      Gate.May.OWNER -> return yours(t, "$button in $app is yours to press, if you want it. JARVIS never pays, deletes, installs or signs in.")
      Gate.May.ASK -> { agree(t, "Press $button in $app?"); still(t, at); t.typed = false; say("Pressing $button") }
      Gate.May.DO -> say("Pressing $button")
    }
    check(t)
    if (!it.node.performAction(AccessibilityNodeInfo.ACTION_CLICK)) throw Refused("It could not be pressed.")
  }

  private fun type(t: Task, at: Int, text: String) {
    val it = still(t, at)
    if (!it.field) throw Refused("Nothing can be typed there.")
    if (text.length > 4000) throw Refused("That is too long to type.")
    if (Gate.phoneCode(text, Gate.calls(t.pack))) throw Refused("That is a phone code. It can change the SIM or the phone, so only the owner types it. Use yours.")
    val app = nameOf(t.pack)
    if (Gate.type(text, t.owner, it.web, t.read.size) == Gate.May.ASK || it.web && t.webbed) { if (!ask(t, "Type this in $app?", Gate.brief(text) + (if (it.web) "\n\nA web page gets it as soon as it is typed." else ""), "Yes, type it")) throw Refused("The owner said no."); t.agreed = text }
    if (it.web) t.webbed = true       // (once without asking: word by word, the owner's own words could spell out something else)
    still(t, at)
    say("Typing in $app")
    check(t); it.node.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
    if (!it.node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text) })) throw Refused("It did not take the words.")
    if (!it.bar && !Gate.search(it.label) && !Gate.search(it.node.viewIdResourceName ?: "")) t.typed = true
  }

  private fun enter(t: Task, at: Int, says: String) {
    val it = still(t, at)
    if (!it.field || Build.VERSION.SDK_INT < 30) throw Refused("Press the button that does it instead.")
    val app = nameOf(t.pack); val words = textOf(it.node)
    when (Gate.enter(it.label, it.node.viewIdResourceName ?: "", words, says, t.typed, words == t.agreed || Gate.own(words, t.owner), it.bar)) {
      Gate.May.OWNER -> return yours(t, "The Enter key in $app is yours to press, if you want it.")
      Gate.May.ASK -> { agree(t, "Send this in $app?"); still(t, at); if (textOf(it.node) != words) throw Refused("The words changed meanwhile."); t.typed = false; say("Sending in $app") }
      Gate.May.DO -> say("Searching in $app")
    }
    check(t)
    if (!it.node.performAction(AccessibilityAction.ACTION_IME_ENTER.id)) throw Refused("It could not be sent that way. Press the button that does it.")
  }

  private fun scroll(t: Task, at: Int, back: Boolean) {
    val it = still(t, at)
    if (!it.list) throw Refused("That does not scroll.")
    say("Scrolling"); check(t)
    if (!it.node.performAction(if (back) AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD else AccessibilityNodeInfo.ACTION_SCROLL_FORWARD)) throw Refused("There is no more that way.")
  }

  /** Asks before something may leave the phone, with what is really written in the app, not what the AI says is. */
  private fun agree(t: Task, title: String) {
    val written = fields(t).joinToString("\n") { Gate.brief(it) }
    if (!ask(t, title, (if (written.isEmpty()) "" else "Written there now:\n$written\n\n") + "Look at the app above to see where it goes.", "Yes")) throw Refused("The owner said no. Do not try it another way.")
  }
  private fun ask(t: Task, title: String, more: String, yes: String): Boolean { check(t); return overlay.ask(title, more, yes).also { check(t); pause(t, 200) } }
  private fun yours(t: Task, why: String) { check(t); overlay.ask("Your turn", why, "Carry on", "Stop").let { if (!it) stop("You stopped it") }; check(t) }
  private fun say(words: String) { main.post { if (task != null) overlay.show(words) } }

  private fun check(t: Task) { t.stopped?.let { throw Stopped(it) }; if (task !== t) throw Stopped("The task is over") }
  private fun pause(t: Task, ms: Long) { val until = SystemClock.uptimeMillis() + ms; while (true) { check(t); val left = until - SystemClock.uptimeMillis(); if (left <= 0) return; Thread.sleep(minOf(left, 60)) } }
  /** Waits until the screen has stopped changing, but not for ever: some never do. */
  private fun settle(t: Task) { val from = SystemClock.uptimeMillis(); pause(t, 250); while (SystemClock.uptimeMillis() - moved < 350 && SystemClock.uptimeMillis() - from < 3000) pause(t, 60) }

  private fun locked() = getSystemService(KeyguardManager::class.java).isKeyguardLocked || !getSystemService(PowerManager::class.java).isInteractive
  private fun english() = resources.configuration.locales[0].language == "en"
  private fun nameOf(pack: String) = try { packageManager.getApplicationLabel(packageManager.getApplicationInfo(pack, 0)).toString() } catch (_: Exception) { pack }
  private fun shown(label: String) = Gate.plain(label).let { if (it.isEmpty()) "a button with no name" else Gate.brief(label, 80) }

  // What is in front
  private fun packOf(w: AccessibilityWindowInfo) = w.root?.packageName?.toString() ?: ""
  private fun apps() = windows.filter { it.type == AccessibilityWindowInfo.TYPE_APPLICATION }.sortedByDescending { it.layer }
  private fun top() = apps().let { all -> all.firstOrNull { it.isActive } ?: all.firstOrNull() }

  /** The windows of the app that is being used, as long as nothing else lies over them. */
  private fun inFront(t: Task): List<AccessibilityNodeInfo> {
    if (t.pack.isEmpty()) throw Refused("Open an app first.")
    val every = windows
    val mine = every.filter { it.type == AccessibilityWindowInfo.TYPE_APPLICATION && packOf(it) == t.pack }.sortedByDescending { it.layer }
    val other = { top()?.let { packOf(it) }.orEmpty() }
    if (mine.isEmpty()) {
      val pack = other(); val name = nameOf(pack)
      throw Refused(if (pack.isEmpty() || Gate.shut(pack, name)) "What is on the screen now is not for you: ${name.ifEmpty { "something of the device's own" }}. Use yours to leave this part to the owner, or open an app." else "$name is in front now. Open it if the task needs it.")
    }
    val at = Rect().also { mine[0].getBoundsInScreen(it) }
    for (w in every) {
      if (w.layer <= mine[0].layer || w.type == AccessibilityWindowInfo.TYPE_ACCESSIBILITY_OVERLAY || w.type == AccessibilityWindowInfo.TYPE_INPUT_METHOD || w.type == AccessibilityWindowInfo.TYPE_SPLIT_SCREEN_DIVIDER) continue
      val over = Rect().also { w.getBoundsInScreen(it) }
      if (over.intersect(at) && over.width().toLong() * over.height() * 5 > at.width().toLong() * at.height()) throw Refused("Something else lies over ${nameOf(t.pack)}: ${nameOf(packOf(w))}. Use yours to leave it to the owner.")
    }
    return mine.mapNotNull { it.root }
  }

  private fun textOf(n: AccessibilityNodeInfo) = if (n.isShowingHintText) "" else n.text?.toString() ?: ""
  private fun hintOf(n: AccessibilityNodeInfo) = listOf(n.hintText, n.contentDescription, if (n.isShowingHintText) n.text else null).filterNotNull().distinct().joinToString(" ")

  /** Every word in it, also in what lies inside. */
  private fun labelOf(n: AccessibilityNodeInfo, out: StringBuilder = StringBuilder(), depth: Int = 0): String {
    listOf(n.contentDescription, n.text).forEach { if (!it.isNullOrBlank() && !out.contains(it)) out.append(it).append(' ') }
    if (depth < 12 && out.length < 600) for (i in 0 until n.childCount) n.getChild(i)?.let { if (it.isVisibleToUser) labelOf(it, out, depth + 1) }
    return out.toString().trim()
  }

  private fun still(t: Task, at: Int): Held {
    check(t)
    val it = t.held[at] ?: throw Refused("There is no number $at on the screen. Look again.")
    look(t, true)
    if (it.node.packageName?.toString() != t.pack || !it.node.refresh() || !it.node.isVisibleToUser || (!it.list && (if (it.field) hintOf(it.node) else labelOf(it.node)) != it.label)) throw Refused("The screen has changed. Look again.")
    if (t.secret) throw Refused("This screen asks for a password, a code or a card. Use yours to leave it to the owner.")
    return it
  }

  /** A tab, as the app itself says to screen readers. (A web page can call anything a tab, so it is not asked there.) */
  private fun isTab(n: AccessibilityNodeInfo) = n.className?.endsWith("TabView") == true || n.className?.endsWith(".Tab") == true || n.extras.getCharSequence("AccessibilityNodeInfo.roleDescription")?.toString().equals("tab", true)

  private fun fields(t: Task): List<String> {
    val out = ArrayList<String>()
    fun walk(n: AccessibilityNodeInfo, depth: Int) {
      if (depth > 60 || out.size > 11 || !n.isVisibleToUser) return
      if (n.isEditable && !n.isPassword && textOf(n).isNotBlank()) out += textOf(n)
      for (i in 0 until n.childCount) n.getChild(i)?.let { walk(it, depth + 1) }
    }
    inFront(t).forEach { walk(it, 0) }
    return out
  }

  /** The screen as words: a number before everything that can be used. Nothing of a screen that asks for a secret is passed on. */
  private fun look(t: Task, only: Boolean = false): JSONObject {
    val roots = try { inFront(t) } catch (x: Refused) { if (only) throw x; t.held = HashMap(); return JSONObject().put("screen", x.why) }
    val held = HashMap<Int, Held>()       // (only: what the screen is like is checked again, and the numbers stay)
    t.secret = false; t.priced = false; t.place = false
    val out = StringBuilder(); var seen = 0; var number = 0; var last = ""; var pages = false; var shut: Boolean? = null; val whole = StringBuilder()
    fun line(words: String) { if (out.length < 9000 && words.isNotBlank()) out.append(words.replace(Regex("\\s+"), " ").trim().take(400)).append('\n') }
    fun walk(n: AccessibilityNodeInfo, depth: Int, told: Boolean, page: Boolean, row: Boolean) {
      if (depth > 60 || ++seen > 3000 || !n.isVisibleToUser) return
      val id = n.viewIdResourceName ?: ""
      val own = listOf(n.contentDescription, n.text).filterNotNull().distinct().joinToString(" ")
      val web = page || n.className?.contains("WebView") == true
      if (web) pages = true
      val bar = !web && Gate.addressBar(if (n.isEditable) hintOf(n) else "", id)
      if (bar && !n.isFocused && textOf(n).isNotBlank()) { shut = shut == true || Gate.shutSite(textOf(n)); pages = true }       // (kept: a browser hides its address while a page scrolls)
      var inside = told
      if (n.isPassword) t.secret = true
      if (n.isEditable) {
        val hint = hintOf(n)
        if (Gate.secret("$hint ${id.substringAfterLast('/')}") || (Gate.code(hint) && hint.length < 60) || (hint.isBlank() && !n.isMultiLine && Gate.code(last))) t.secret = true
        held[++number] = Held(n, hint, true, web = web || bar, bar = bar)
        if (!bar && !Gate.search(hint) && !Gate.search(id)) t.place = true
        line("[$number] field${if (hint.isBlank()) "" else " “$hint”"}${if (n.isFocused) " (chosen)" else ""}: ${Gate.hide(textOf(n))}")
        inside = true
      } else if (n.isClickable && n.isEnabled) {
        val label = labelOf(n); whole.append(label).append(' ')
        held[++number] = Held(n, label, false, tab = !web && isTab(n), row = row || web)
        line("[$number] ${Gate.hide(label, last).ifEmpty { "(no name${if (id.isEmpty()) "" else ": " + id.substringAfterLast('/')})" }}${if (n.isCheckable) (if (n.isChecked) " (on)" else " (off)") else ""}${if (n.isSelected) " (chosen)" else ""}")
        inside = true
      } else if (n.isScrollable) { held[++number] = Held(n, "", false, true); line("[$number] list that scrolls") }
      else if (!told) { line(Gate.hide(own, last)); whole.append(own).append(' ') }
      if (own.isNotBlank()) last = own
      for (i in 0 until n.childCount) n.getChild(i)?.let { walk(it, depth + 1, inside, web, row || n.isScrollable) }
    }
    roots.forEach { walk(it, 0, false, false, false) }
    t.priced = Gate.priced(whole.toString()); if (Gate.poll(whole.toString())) t.polls += t.pack       // (kept: its question may be scrolled away)
    shut?.let { t.sites[t.pack] = it }
    if (pages && t.sites[t.pack] == true) t.secret = true
    if (only) return JSONObject()
    t.read += t.pack; t.held = if (t.secret) HashMap() else held
    if (t.secret) return JSONObject().put("screen", "This screen is for a password, a code, a card or money, so nothing of it is shown to you. Use yours to leave it to the owner, or back.")
    return JSONObject().put("app", nameOf(t.pack)).put("screen", out.toString().ifEmpty { "(Nothing on this screen can be read.)" })
  }

  /** While a task runs, JARVIS is behind other apps, and the phone would put it to sleep. This holds it awake; it ends with the task. */
  private fun stayAwake() = main.post {
    if (awake != null) return@post
    val line = object : ServiceConnection { override fun onServiceConnected(n: ComponentName?, b: IBinder?) {} ; override fun onServiceDisconnected(n: ComponentName?) {} }
    awake = line
    try { bindService(Intent().setClassName(PHONE, "app.jarvis.hands.link.Awake"), line, Context.BIND_AUTO_CREATE or Context.BIND_IMPORTANT) } catch (_: Exception) { }
  }.let {}
  private fun letSleep() { awake?.let { try { unbindService(it) } catch (_: Exception) { } }; awake = null }
}
