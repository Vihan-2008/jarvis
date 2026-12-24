package app.jarvis.hands

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView

/** What it is, what turning it on allows, and the two switches. */
class MainActivity : Activity() {
  override fun onCreate(state: Bundle?) { super.onCreate(state); draw() }
  override fun onResume() { super.onResume(); draw() }

  private fun draw() {
    val on = HandsService.now != null
    val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(28), dp(20), dp(32)) }
    fun add(view: View, above: Int) = page.addView(view, LinearLayout.LayoutParams(-1, WRAP_CONTENT).apply { topMargin = dp(above) })
    fun part(head: String, body: String) = add(LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL; background = plate(R.color.surface, 16, true); setPadding(dp(16), dp(14), dp(16), dp(16))
      addView(words(17f, R.color.ink).apply { text = head; typeface = android.graphics.Typeface.create("sans-serif-medium", 0); if (Build.VERSION.SDK_INT >= 28) isAccessibilityHeading = true })
      addView(words(15f, R.color.soft).apply { text = body; setPadding(0, dp(4), 0, 0) })
    }, 14)
    page.addView(ImageView(this).apply { setImageResource(R.mipmap.icon); importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO }, LinearLayout.LayoutParams(dp(64), dp(64)))
    add(words(28f, R.color.ink).apply { text = "JARVIS Hands"; typeface = android.graphics.Typeface.create("sans-serif-medium", 0); if (Build.VERSION.SDK_INT >= 28) isAccessibilityHeading = true }, 14)
    add(words(16f, R.color.soft).apply { text = if (on) "It is on. Give JARVIS a task for your apps, and it asks before it uses each one." else "It is off, and does nothing until you turn it on. It lets JARVIS tap and type in your other apps when you ask it to." }, 4)
    if (on) {
      add(button("Turn it off now", true) { HandsService.now?.let { it.stop("Hands was switched off"); it.disableSelf() }; page.postDelayed({ draw() }, 400) }, 20)
      part("If a payment app does not open", "Some payment apps refuse to work while any app may read the screen. Turn this off with the button above, pay, and turn it on again when you want it.")
    } else add(button("Turn it on", true) { go(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }, 20)
    part("What turning it on allows", "Android calls it an accessibility service. It could read every screen and press anything, so this is a big yes. JARVIS Hands uses it only during a task you give, and only in the apps you say yes to.")
    part("Where the words go", "The words on the screen of those apps go to an AI, because that is what decides the next step: the Claude or ChatGPT on your computer while JARVIS is connected to it, or else the AI whose key is on this device. You are told which one before it uses an app. No pictures of the screen are taken. Screens that ask for a password, a code or a card are not passed on.")
    part("What it asks, and what it never does", "It asks before it sends, posts or calls. It never pays, deletes, installs, signs in or fills in passwords: it stops, and leaves that to you. Banking, payment and password apps and the phone’s settings are off limits. Stop is on the screen the whole time.")
    if (!on) {
      part("How to turn it on", "Press the button, choose JARVIS Hands in the list, which may be under “Downloaded apps” or “Installed apps”, and turn it on. For an app that did not come from a store, Android may say the setting is restricted. If you want to go on, open App info below, press ⋮ and choose “Allow restricted settings”. If your phone still does not allow it, leave it off: the rest of JARVIS works without it.")
      add(button("App info", false) { go(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName"))) }, 14)
    }
    val wide = resources.displayMetrics.widthPixels
    setContentView(ScrollView(this).apply {
      fitsSystemWindows = true; isFillViewport = true
      addView(LinearLayout(context).apply { gravity = Gravity.CENTER_HORIZONTAL; addView(page, LinearLayout.LayoutParams(minOf(wide, dp(640)), WRAP_CONTENT)) })
    })
  }
  override fun onConfigurationChanged(config: android.content.res.Configuration) { super.onConfigurationChanged(config); draw() }
  private fun go(intent: Intent) { try { startActivity(intent) } catch (_: Exception) { startActivity(Intent(Settings.ACTION_SETTINGS)) } }
}
