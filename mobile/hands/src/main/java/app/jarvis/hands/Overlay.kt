package app.jarvis.hands

import android.accessibilityservice.AccessibilityService
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.text.TextUtils
import android.view.ContextThemeWrapper
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowInsets
import android.view.WindowManager
import android.view.animation.PathInterpolator
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** What the owner sees over the other apps: what is being done with a Stop button, and the questions. A yes counts only from a real
 *  touch on a card that nothing lies over. */
class Overlay(private val service: AccessibilityService, private val onStop: () -> Unit) {
  private val main = Handler(Looper.getMainLooper())
  private val windows = service.getSystemService(WindowManager::class.java)
  private var bar: View? = null; private var words: TextView? = null; private var card: View? = null
  private var step = ""; private var drawCard: (() -> Unit)? = null
  private class Question { val wait = CountDownLatch(1); @Volatile var said = false; fun answer(yes: Boolean) { if (wait.count > 0) { said = yes; wait.countDown() } } }
  @Volatile private var waits: Question? = null
  private val away = Runnable { hide() }

  fun show(text: String) {
    main.removeCallbacks(away); step = text
    if (waits == null) removeCard()
    if (bar == null) bar = makeBar().also { add(it, Gravity.TOP or Gravity.CENTER_HORIZONTAL) }
    words?.text = text
  }
  fun hide() { main.removeCallbacks(away); bar?.let(::drop); bar = null; words = null; removeCard() }
  /** The size, the colours or the way the device is held changed. */
  fun again() { val card = drawCard; if (bar != null) { bar?.let(::drop); bar = null; show(step); if (waits != null) words?.text = "Waiting for you" }; if (card != null) { removeCard(); card() } }
  /** Lets go of the question that waits, as a no. */
  fun letGo() { waits?.answer(false) }

  /** Waits for the owner. Not from the main thread. */
  fun ask(title: String, more: String, yes: String, no: String = "No"): Boolean {
    val it = Question(); waits = it
    main.post { if (waits === it) { words?.text = "Waiting for you"; put { makeCard(title, more, listOf(no to { it.answer(false) }, yes to { it.answer(true) })) } } }
    val in_ = it.wait.await(5, TimeUnit.MINUTES)
    waits = null
    main.post { if (waits == null) removeCard() }
    if (!in_) onStop()
    return in_ && it.said
  }
  fun done(title: String, text: String) {
    hide()
    if (text.isBlank()) return
    put { makeCard(title, text, listOf("Close" to { hide() }, "Open JARVIS" to { hide(); service.packageManager.getLaunchIntentForPackage(PHONE)?.let { service.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } })) }
    main.postDelayed(away, 12_000)
  }

  private fun put(make: () -> View) { removeCard(); drawCard = { card = make().also { add(it, Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL); rise(it) } }; drawCard?.invoke() }
  private fun removeCard() { card?.let(::drop); card = null; drawCard = null }
  private fun drop(view: View) { try { windows.removeViewImmediate(view) } catch (_: Exception) { } }
  private fun add(view: View, where: Int) {
    val wide = service.resources.displayMetrics.widthPixels
    windows.addView(view, WindowManager.LayoutParams(minOf(wide, look().dp(480)), WRAP_CONTENT, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
      WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL, PixelFormat.TRANSLUCENT).apply {
        gravity = where; title = "JARVIS Hands"; if (Build.VERSION.SDK_INT >= 30) fitInsetsTypes = 0
        y = if (where and Gravity.TOP == Gravity.TOP) edge(true) else edge(false)
      })
  }
  /** What the clock at the top, or the bar at the bottom, takes up. */
  private fun edge(top: Boolean): Int {
    if (Build.VERSION.SDK_INT >= 30) return windows.currentWindowMetrics.windowInsets.getInsetsIgnoringVisibility(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout()).let { if (top) it.top else it.bottom }
    val id = service.resources.getIdentifier(if (top) "status_bar_height" else "navigation_bar_height", "dimen", "android")
    return if (id > 0) service.resources.getDimensionPixelSize(id) else 0
  }
  private fun rise(view: View) {
    if (Settings.Global.getFloat(service.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f) return
    val inner = (view as LinearLayout).getChildAt(0); inner.alpha = 0f; inner.translationY = look().dp(24).toFloat()
    inner.animate().alpha(1f).translationY(0f).setDuration(320).setInterpolator(PathInterpolator(0.2f, 0f, 0f, 1f)).start()
  }
  private fun look(): Context = ContextThemeWrapper(service, R.style.Hands)

  private fun makeBar(): View {
    val c = look()
    val text = c.words(15f, R.color.ink).apply { maxLines = 1; ellipsize = TextUtils.TruncateAt.END; accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE }
    words = text
    val row = LinearLayout(c).apply {
      gravity = Gravity.CENTER_VERTICAL; background = c.plate(R.color.surface, 26, true); elevation = c.dp(6).toFloat(); setPadding(c.dp(18), c.dp(5), c.dp(5), c.dp(5))
      addView(text, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
      addView(c.button("Stop", false) { onStop() }.apply { contentDescription = "Stop JARVIS" })
    }
    return frame(c, row)
  }
  private fun makeCard(title: String, more: String, buttons: List<Pair<String, () -> Unit>>): View {
    val c = look()
    val high = service.resources.displayMetrics.heightPixels
    val shown = SystemClock.uptimeMillis()
    val body = object : ScrollView(c) { override fun onMeasure(w: Int, h: Int) = super.onMeasure(w, View.MeasureSpec.makeMeasureSpec(high * 3 / 10, View.MeasureSpec.AT_MOST)) }
    body.isFocusable = false; body.defaultFocusHighlightEnabled = false
    body.addView(c.words(15f, R.color.soft).apply { text = more; setPadding(0, 0, c.dp(4), 0) })
    val plate = LinearLayout(c).apply {
      orientation = LinearLayout.VERTICAL; background = c.plate(R.color.surface, 24, true); elevation = c.dp(8).toFloat(); setPadding(c.dp(20), c.dp(18), c.dp(20), c.dp(16))
      addView(c.words(18f, R.color.ink).apply { text = title; typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL); if (Build.VERSION.SDK_INT >= 28) isAccessibilityHeading = true; accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_ASSERTIVE })
      addView(body, LinearLayout.LayoutParams(-1, WRAP_CONTENT).apply { topMargin = c.dp(6) })
      addView(LinearLayout(c).apply {
        buttons.forEachIndexed { i, (name, act) ->
          // (a card that has only just come up is not answered by a touch that was meant for the app below)
          val last = i == buttons.size - 1
          val button = c.button(name, last) { if (SystemClock.uptimeMillis() - shown > 600) { if (last && body.canScrollVertically(1)) body.smoothScrollBy(0, body.height * 4 / 5) else act() } } as TextView
          // (a yes is only there once all of the question has been on the screen)
          if (last) { val name_ = { val want = if (body.canScrollVertically(1)) "Show the rest" else name; if (button.text != want) button.post { button.text = want } }; body.setOnScrollChangeListener { _, _, _, _, _ -> name_() }; body.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> name_() } }
          addView(button, LinearLayout.LayoutParams(0, -1, 1f).apply { if (i > 0) marginStart = c.dp(10) })
        }
      }, LinearLayout.LayoutParams(-1, WRAP_CONTENT).apply { topMargin = c.dp(16) })
    }
    return frame(c, plate)
  }
  private fun frame(c: Context, inside: View) = LinearLayout(c).apply { orientation = LinearLayout.VERTICAL; clipToPadding = false; clipChildren = false; setPadding(c.dp(12), c.dp(8), c.dp(12), c.dp(14)); addView(inside, LinearLayout.LayoutParams(-1, WRAP_CONTENT)) }
}

fun Context.dp(n: Int) = (n * resources.displayMetrics.density + 0.5f).toInt()
fun Context.plate(color: Int, round: Int, edge: Boolean = false) = GradientDrawable().apply { setColor(getColor(color)); cornerRadius = dp(round).toFloat(); if (edge) setStroke(maxOf(1, dp(1) / 2), getColor(R.color.line)) }
fun Context.words(size: Float, color: Int) = TextView(this).apply { textSize = size; setTextColor(getColor(color)); setLineSpacing(0f, 1.15f) }
fun Context.button(name: String, main: Boolean, act: () -> Unit) = TextView(this).apply {
  text = name; textSize = 16f; gravity = Gravity.CENTER; minHeight = dp(48); setPadding(dp(18), dp(10), dp(18), dp(10))
  typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL); setTextColor(getColor(if (main) R.color.bg else R.color.ink))
  background = RippleDrawable(ColorStateList.valueOf(0x33808080), plate(if (main) R.color.ink else R.color.raised, 22), null)
  accessibilityDelegate = object : View.AccessibilityDelegate() { override fun onInitializeAccessibilityNodeInfo(v: View, i: android.view.accessibility.AccessibilityNodeInfo) { super.onInitializeAccessibilityNodeInfo(v, i); i.className = "android.widget.Button" } }
  filterTouchesWhenObscured = true
  setOnTouchListener { _, e -> e.flags and android.view.MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED != 0 }
  setOnClickListener { act() }
}
