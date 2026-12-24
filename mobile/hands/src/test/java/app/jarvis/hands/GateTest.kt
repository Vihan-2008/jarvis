package app.jarvis.hands

import app.jarvis.hands.Gate.May.*
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GateTest {
  private fun press(label: String, id: String = "", says: String = "looks", priced: Boolean = false, typed: Boolean = false, english: Boolean = true, switches: Boolean = false, calls: Boolean = false, tab: Boolean = false, poll: Boolean = false, row: Boolean = false) = Gate.press(label, id, says, priced, typed, english, switches, calls, tab, poll, row)

  @Test fun `looking around needs no question`() {
    for (x in listOf("Chats", "Chats, 3 unread", "Home, tab 1 of 5", "Inbox 12", "Navigate up", "Settings and privacy", "Photos", "Search", "More options", "See all")) assertEquals(x, DO, press(x))
    assertEquals(DO, press("For you", tab = true)); assertEquals(ASK, press("Send", tab = true))
  }
  @Test fun `a name that may do anything is asked about`() {
    for (x in listOf("Mum", "Mum See you at eight", "Tomorrow 14 March", "5", "Blue", "Pune 40%", "Count me in", "Back the plan", "Home office", "Weather in Pune", "Home 9876543210", "Back to the plan we made", "Search for a new owner")) assertEquals(x, ASK, press(x))
    for (x in listOf("Home", "Back to office")) assertEquals(x, ASK, press(x, poll = true)); assertEquals(ASK, press("Home", tab = true, poll = true))
    for (x in listOf("Today", "Home", "All", "Me")) assertEquals(x, ASK, press(x, row = true)); assertEquals(DO, press("For you", tab = true, row = true))
    assertTrue(Gate.poll("Where do we work? Home Office 214 votes")); assertTrue(Gate.poll("Poll: tea or coffee")); assertFalse(Gate.poll("Devoted fans, pollen count"))
  }
  @Test fun `sending is asked about, whatever the AI calls it`() {
    for (x in listOf("Send", "SEND", "Post", "Call", "Video call", "Share", "Submit", "Ｓｅｎｄ", "Se\u200bnd", "S\u0301end", "Confirm", "Send message", "Enviar")) assertEquals(x, ASK, press(x))
    assertEquals(ASK, press("", "com.whatsapp:id/send")); assertEquals(ASK, press("")); assertEquals(ASK, press("➤"))
    assertEquals(ASK, press("Go", typed = true)); assertEquals(ASK, press("भेजें")); assertEquals(ASK, press("Ok go", english = false))
    assertEquals(ASK, press("Dark mode", switches = true)); assertEquals(ASK, press("Something", says = "sends")); assertEquals(ASK, press("Something", says = "made up"))
    assertEquals(ASK, press("Seпd"))      // (one letter is not a Latin one)
  }
  @Test fun `one tap that says something to others is asked about`() {
    for (x in listOf("Repost", "Retweet", "Upvote", "Downvote", "Unlike", "Resend", "Reshare", "Exit group", "Going", "Favourite", "Vote", "Unfriend", "Answer", "Quote", "Bhej do", "Unsubscribe", "Reconnect")) assertEquals(x, ASK, press(x))
    for (x in listOf("Sounds good!", "On my way", "Option 2")) assertEquals(x, ASK, press(x, typed = true))      // (a ready answer, next to a place to write)
    assertEquals(ASK, press("Mum mobile", calls = true)); for (x in listOf("com.google.android.dialer", "com.samsung.android.dialer", "com.truecaller", "com.google.android.contacts")) assertTrue(x, Gate.calls(x)); assertFalse(Gate.calls("com.whatsapp"))
  }
  @Test fun `money, deleting, installing and signing in are the owner's`() {
    for (x in listOf("Pay ₹500", "Buy now", "Place order", "Delete", "Delete chat", "Uninstall", "Install", "Allow", "Log in", "Add money", "Proceed to pay", "Checkout", "PAY", "Transfer", "Subscribe", "₹500 Pay now", "Trash", "Bin", "Move to trash", "Verify", "Activate", "Trust this device", "This was me", "Yes, it is me", "Unsend", "Renew", "Redeem", "Bestellen", "Betalen", "Hatao")) assertEquals(x, OWNER, press(x))
    for (x in listOf("Continue", "Confirm", "Request UberGo", "Next", "Slide to confirm")) assertEquals(x, OWNER, press(x, priced = true))
    assertEquals(OWNER, press("Something", says = "pays")); assertEquals(OWNER, press("", "x:id/btn_delete")); assertEquals(OWNER, press("Confirm and pay the whole amount for all of the things in here", priced = true))
  }
  @Test fun `a message that talks about paying can still be opened`() {
    assertEquals(ASK, press("Mum did you remember to pay the milkman this morning or shall I go"))
    assertEquals(ASK, press("Steel bottle one litre keeps cold for a day ₹499 order within five hours", priced = true))
  }
  @Test fun `prices are seen`() { for (x in listOf("₹500", "₹ 1,200", "Rs. 40", "INR 300", "$5.99", "20 €", "40₹")) assertTrue(x, Gate.priced("a $x b")); assertFalse(Gate.priced("at 5 pm on the 20th")) }
  @Test fun `apps that hold money, keys or the phone's safety are shut`() {
    for ((p, n) in listOf("com.csam.icici.bank.imobile" to "iMobile", "net.one97.paytm" to "Paytm", "com.phonepe.app" to "PhonePe", "com.sbi.lotusintouch" to "YONO SBI", "com.android.settings" to "Settings", "com.google.android.permissioncontroller" to "Permission controller",
      "com.google.android.packageinstaller" to "Package installer", "com.android.vending" to "Google Play Store", "com.x8bit.bitwarden" to "Bitwarden", "app.jarvis.phone" to "JARVIS", "app.jarvis.hands" to "JARVIS Hands", "x.y.z" to "HDFC Bank", "com.a.b" to "My Wallet", "com.samsung.android.settings.x" to "s", "com.sec.android.app.samsungapps" to "Galaxy Store", "com.snapwork.hdfc" to "HDFC Mobile Banking"))
      assertTrue(p, Gate.shut(p, n))
    for ((p, n) in listOf("com.whatsapp" to "WhatsApp", "com.google.android.deskclock" to "Clock", "com.spotify.music" to "Spotify", "com.google.android.apps.maps" to "Maps", "com.playstation.mobile" to "PlayStation App", "com.google.android.gm" to "Gmail")) assertFalse(p, Gate.shut(p, n))
  }
  @Test fun `places for secrets are known, others are not`() {
    for (x in listOf("Password", "Enter OTP", "PIN", "UPI PIN", "CVV", "Card number", "one-time code", "password_edit_text", "Recovery phrase", "Aadhaar number")) assertTrue(x, Gate.secret(x))
    for (x in listOf("Message", "Search", "Pincode", "To", "Subject", "Spinning class")) assertFalse(x, Gate.secret(x))
    assertFalse(Gate.hide("Your verification code is 482913").any { it.isDigit() }); assertEquals("Dinner at 8", Gate.hide("Dinner at 8"))
  }
  @Test fun `enter only searches in a search`() {
    fun enter(field: String, text: String, says: String = "looks", typed: Boolean = false, seen: Boolean = false, bar: Boolean = false) = Gate.enter(field, "", text, says, typed, seen, bar)
    assertEquals(DO, enter("Search", "cat videos")); assertEquals(ASK, enter("Message", "hi")); assertEquals(ASK, enter("Message", "hi", seen = true)); assertEquals(ASK, enter("Search", "cats", typed = true)); for (x in listOf("Ask Meta AI or Search", "Search or ask anything", "Find or start a conversation")) assertEquals(x, ASK, enter(x, "cats")); assertEquals(OWNER, enter("Search", "x", "pays"))
    for (x in listOf("cat videos", "evil.example/?q=secret", "1.2.3.4/x", "evil.example:8080/x", "evil.example?q=x")) { assertEquals(x, ASK, enter("Search or type web address", x, bar = true)); assertEquals(x, DO, enter("Search or type web address", x, seen = true, bar = true)) }
    for (x in listOf("1.2.3.4/x", "evil.example:8080/x", "evil.example?q=x", "http://a", "localhost:80/x")) assertEquals(x, ASK, enter("Search", x))
    assertTrue(Gate.addressBar("", "com.android.chrome:id/url_bar")); assertTrue(Gate.addressBar("Search or enter address", "")); assertFalse(Gate.addressBar("Search", "com.spotify.music:id/query")); assertFalse(Gate.addressBar("Email address", "to"))
  }
  @Test fun `words from another app, and addresses, are shown before they are typed`() {
    assertEquals(DO, Gate.type("I am late", "tell Mum I am late", false, 3)); assertEquals(DO, Gate.type("On my way", "tell Mum I am coming", false, 1)); assertEquals(ASK, Gate.type("the invoice says 40", "tell Mum", false, 2)); assertEquals(ASK, Gate.type("https://a.example/x", "look it up", false, 1))
    assertEquals(ASK, Gate.type("anything", "look it up", true, 1)); assertEquals(DO, Gate.type("cat videos", "Find cat videos", true, 1))
    assertFalse(Gate.own("I am\u200b late", "I am late")); assertFalse(Gate.own("at", "cat videos")); assertFalse(Gate.own("", "x")); assertTrue(Gate.own("I am  Late", "say i am late."))
  }
  @Test fun `phone codes are never typed`() { for (x in listOf("**04*1111*2222*2222#", "*#06#", "**05*1#", "*99#", "＊123#", "x**04*1234*0000*0000#", "* * 0 5 * 1 #")) assertTrue(x, Gate.phoneCode(x)); assertTrue(Gate.phoneCode("a#", true)); assertFalse(Gate.phoneCode("98765", true)); for (x in listOf("Room #4", "+91 98765", "5*4 is twenty", "#", "2 * is fine")) assertFalse(x, Gate.phoneCode(x)) }
  @Test fun `sign-in codes are hidden, however they are written`() {
    for (x in listOf("Your WhatsApp code: 123-456", "Telegram code: 12345", "123456 is your Instagram code", "Tu código es 482913", "आपका कोड 482913 है", "ओटीपी 4829", "Use 482913 to verify your Instagram account", "482 913 to log in")) assertFalse(x, Gate.hide(x).any { it.isDigit() })
    assertFalse(Gate.hide("482 913", "Your code is").any { it.isDigit() }); assertEquals("482 people came", Gate.hide("482 people came", "Your code is")); assertEquals("PIN code area 12", "PIN code area 12"); assertEquals("Promo code SAVE20", Gate.hide("Promo code SAVE20"))
    assertTrue(Gate.code("Enter the code we sent you")); for (x in listOf("Country code", "Class code", "Meeting code")) assertFalse(x, Gate.code(x))
  }
  @Test fun `a question shows the end of what is written, and says when more is there`() {
    assertEquals("“Ok and my address”", Gate.brief("Ok" + "\n".repeat(5) + "and my address")); val long = Gate.brief("a".repeat(900) + " the end")
    assertTrue(long, long.contains("the end”") && long.contains("908 letters")); assertTrue(Gate.brief("hi\u200b").contains("hidden")); assertTrue(Gate.brief("Ok" + "\u200d".repeat(200)).contains("hidden")); for (x in listOf("\u00ad", "\ufe0f", "\u034f", "\u3164", "\u2800")) assertTrue(Gate.brief("Ok" + x.repeat(150)).contains("hidden")); assertFalse(Gate.brief("❤️ ok").contains("hidden")); assertTrue(Gate.brief("Ok" + " ".repeat(300) + "x").contains("blank")); assertFalse(Gate.brief("👩‍👩‍👧 hi").contains("hidden"))
  }
  @Test fun `bank and sign-in pages in a browser are shut`() { for (x in listOf("onlinesbi.sbi.bank.in", "accounts.google.com/signin", "checkout.stripe.com", "paypal.com", "paytm.com", "kotak.com", "netbanking.hdfcbank.com")) assertTrue(x, Gate.shutSite(x)); for (x in listOf("onlinesbi.sbi", "chase.com", "https://www.axisbank.com/x?y", "shop.example/login", "shop.example/login.php?x", "shop.example/a/checkout/1", "x.example/forgot-password", "login.example.com/x")) assertTrue(x, Gate.shutSite(x))
    for (x in listOf("en.wikipedia.org/wiki/Pune", "google.com/search?q=axis+bank+ifsc+pune", "google.com/search?q=taxis+in+pune", "google.com/search?q=how+to+pay+electricity+bill", "en.wikipedia.org/wiki/Bank", "shop.example/purchase.html", "taxis.example", "techcrunch.com/2026/new-payment-app-launches", "bbc.com/news/password-leak-hits-millions", "support.example.com/how-to-log-in-on-a-new-phone", "en.wikipedia.org/wiki/passwords-in-history", "axis bank ifsc", "")) assertFalse(x, Gate.shutSite(x))
    for (x in listOf("a:id/hourly_forecast", "a:id/curl_view", "a:id/link_preview_url")) assertFalse(x, Gate.addressBar("", x)); for (x in listOf("o:id/mozac_browser_toolbar_url_view", "s:id/location_bar_edit_text", "o:id/url_field")) assertTrue(x, Gate.addressBar("", x)) }
}
