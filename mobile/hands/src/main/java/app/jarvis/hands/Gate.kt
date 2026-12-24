package app.jarvis.hands

import java.text.Normalizer
import java.util.Locale

/** What may be done without asking, what the owner is asked about first, and what is left to the owner's own finger.
 *  Decided here, in this app, from what is really on the screen. What the AI says about a step can only make it stricter. */
object Gate {
  enum class May { DO, ASK, OWNER }

  /** Apps nothing is ever read or pressed in: they hold money, keys, or the phone's own safety. */
  private val SHUT = setOf(
    "app.jarvis.hands", "app.jarvis.phone", "android", "com.android.systemui", "com.android.vending", "com.android.shell", "com.google.android.gms", "com.android.stk",
    "com.google.android.apps.nbu.paisa.user", "com.google.android.apps.walletnfcrel", "com.phonepe.app", "net.one97.paytm", "in.org.npci.upiapp", "com.dreamplug.androidapp", "in.amazon.mShop.android.pay",
    "com.samsung.android.spay", "com.samsung.android.spaylite", "com.samsung.android.samsungpass", "com.samsung.knox.securefolder", "com.paypal.android.p2pmobile", "com.venmo", "com.squareup.cash", "com.revolut.revolut",
    "com.agilebits.onepassword", "com.onepassword.android", "com.x8bit.bitwarden", "com.lastpass.lpandroidapp", "com.dashlane", "com.google.android.apps.authenticator2", "com.azure.authenticator", "com.authy.authy",
    "com.coinbase.android", "io.metamask", "com.binance.dev", "com.zerodha.kite3", "com.nextbillion.groww", "com.robinhood.android", "com.upstox.pro",
  )
  private val SHUT_PARTS = Regex("packageinstaller|permissioncontroller|\\.settings\\b|securitycenter|devicecare|\\bsm\\.devsecurity|appstore|\\bfdroid\\b|bank|wallet|\\bupi\\b|\\bpay\\b|password|passkey|authenticat|keepass|\\botp\\b|\\bvpn\\b")
  private val SHUT_NAMES = Regex("\\b(bank|banking|wallet|upi|pay|payments?|bhim|yono|passwords?|authenticator|otp|trading|demat|broker|crypto|settings|app ?store|play ?store|galaxy store)\\b")
  fun shut(pack: String, name: String) = pack in SHUT || SHUT_PARTS.containsMatchIn(pack.lowercase(Locale.ROOT)) || SHUT_NAMES.containsMatchIn(plain(name))

  private val OWNER = words("pay|pays|paying|payment|buy|purchase|checkout|check out|place order|order|order now|subscribe|subscription|start trial|free trial|donate|tip|recharge|top up|repay|reorder|redeem|renew|boost|add money|add card|transfer|withdraw|deposit|bid|bet|invest|trade|sell|book|book now|upgrade|" +
    "delete|remove|erase|trash|bin|unsend|uninstall|reinstall|install|format|wipe|reset|empty|clear|clear all|discard|log out|logout|sign out|log in|login|sign in|sign up|deactivate|close account|allow|grant|authorize|authorise|verify|activate|trust|was me|it s me|it is me|" +
    "pagar|comprar|eliminar|borrar|payer|acheter|supprimer|effacer|bezahlen|kaufen|loschen|paga|acquista|elimina|excluir|hapus|bayar|beli|sil|satin al|ode|bhugtan|kharide|hataye|hataen|hatao|hata do|mitao|mita do|betalen|kopen|verwijderen|bestellen|supprime|kaufe")
  private val ASK = words("(?:re|un|up|down|dis)?", "send|vote|going|not going|interested|rsvp|favourite|favorite|heart|sends|post|posts|share|reply|publish|comment|call|dial|video call|voice call|submit|confirm|ok|okay|yes|accept|agree|approve|continue|proceed|next|done|finish|save|apply|join|friend|follow|unfollow|exit|answer|quote|claim|tweet|retweet|repost|tag|poke|knock|like|react|vote|rate|review|invite|add|create|upload|" +
    "forward|request|report|block|unblock|mute|move|rename|edit|change|update|turn on|turn off|enable|disable|start|stop|record|go live|schedule|set|import|export|sync|connect|disconnect|pair|link|unlink|cancel|decline|reject|leave|unsubscribe|print|archive|download|" +
    "enviar|publicar|llamar|envoyer|publier|appeler|senden|teilen|anrufen|invia|chiama|kirim|panggil|gonder|ara|bhej|bhejo|bheje|bhejen|versturen|verstuur|delen|bellen")
  /** On a page with prices, these can be the last step of paying. */
  private val LAST = words("confirm|request|continue|proceed|next|done|submit|yes|ok|okay|accept|agree|approve|place|finish|start|apply|join|add|complete|swipe|slide|get")
  private val PRICE = Regex("[₹$€£¥₩₽₺₫₱฿]\\s?\\d|\\d\\s?[₹€£¥₩₽₺₫₱฿]|\\b(rs|inr|usd|eur|gbp|aed|sgd)\\.?\\s?\\d", RegexOption.IGNORE_CASE)
  private val SECRET = Regex("pass(word|code|phrase|key)|\\bpin\\b|\\bupi pin\\b|\\botp\\b|one[- ]?time|verification code|security code|login code|2fa|\\bcvv\\b|\\bcvc\\b|card number|account number|\\biban\\b|\\bifsc\\b|aadhaar|\\bpan\\b|\\bssn\\b|social security|expiry|mm ?/ ?yy|seed phrase|recovery (phrase|key|code)")
  private val SEARCH = Regex("\\bsearch|\\bfind\\b|\\bquery\\b|buscar|suche|recherche|\\bcari\\b|url_bar|omnibox|address bar")
  /** Something a browser may take for an address. */
  private val ADDRESS = Regex("://|\\bwww\\.|\\S\\.\\p{L}{2,}|\\d+\\.\\d+\\.\\d+\\.\\d+|^\\S*[:/?=]\\S+$", RegexOption.IGNORE_CASE)
  private val BAR_ID = Regex("(^|_)url(_|$)|omnibox|omnibar|location_?bar|address_?bar"); private val NO_BAR = Regex("preview|link|share"); private val BAR_NAME = Regex("\\b(web|enter|type|or) (address|url)\\b|address bar|\\burl\\b")
  /** Where a browser shows its address, and takes a new one. */
  fun addressBar(label: String, id: String) = id.substringAfterLast('/').lowercase(Locale.ROOT).let { BAR_ID.containsMatchIn(it) && !NO_BAR.containsMatchIn(it) } || BAR_NAME.containsMatchIn(plain(label))

  private fun words(all: String) = words("", all)
  private fun words(before: String, all: String) = Regex("(?<![\\p{L}\\p{N}])$before(" + all.split("|").joinToString("|") { Regex.escape(it).replace(" ", "\\E\\s+\\Q") } + ")(?![\\p{L}\\p{N}])")
  /** Without capitals, accents, hidden characters or letters that only look like Latin ones (full-width, bold, …). */
  fun plain(text: String): String = Normalizer.normalize(text, Normalizer.Form.NFKD).replace(Regex("[\\p{M}\\p{Cf}]"), "").replace(Regex("[_\\-/·•|]+"), " ").replace(Regex("(?<=[a-z])(?=[A-Z])"), " ").lowercase(Locale.ROOT).replace(Regex("\\s+"), " ").trim()
  private fun foreign(text: String) = plain(text).any { it.isLetter() && it !in 'a'..'z' }

  fun priced(screen: String) = PRICE.containsMatchIn(screen)
  /** A place for a password, a code or a card: the whole screen is left to the owner. */
  fun secret(label: String) = SECRET.containsMatchIn(plain(label))
  private val CODE = Regex("\\bcodes?\\b|\\bcodigo\\b|\\bkode\\b|\\bkod\\b|\\bcodice\\b"); private val CODE_ELSE = Regex("कोड|ओटीपी|码|碼|コード|код|코드|رمز")
  private val PLAIN_CODE = Regex("\\b(promo|coupon|discount|voucher|referral|country|area|dialling|dial|postal|post|zip|qr|bar|source|dress|meeting|class|invite|invitation|room|join|gift|tracking|error|party|game) ?codes?\\b")
  /** Words that come with a sign-in code, in a message or above the place it is typed. */
  fun code(text: String) = secret(text) || CODE_ELSE.containsMatchIn(text.lowercase(Locale.ROOT)) || CODE.containsMatchIn(plain(text).replace(PLAIN_CODE, " "))
  fun search(label: String) = SEARCH.containsMatchIn(plain(label)) || label.contains("url_bar")

  /** An address in a browser that nothing is read or pressed on. */
  private val SITE = Regex("bank|wallet|paypal|razorpay|stripe|\\bpay\\b|\\bupi\\b|coinbase|binance|zerodha|vault|\\baccounts?\\.|\\bauth\\b|paytm|phonepe|mobikwik|\\bcred\\.|gpay|kotak|hdfc|icici|\\bsbi|onlinesbi|\\baxis|groww|upstox|angelone|robinhood|kraken|crypto|revolut|\\bwise\\.|monzo|venmo|\\bcash\\.app|\\bchase\\.|wellsfargo|\\bciti\\.|barclays|hsbc|lloyds|santander|americanexpress|fidelity|schwab|bitwarden|lastpass|1password")
  private val SITE_PAGE = Regex("checkout|payment|billing|password|\\b(sign|log)[-_]?in\\b|\\boauth\\b|2fa")
  private val SITE_PART = Regex("(checkout|payments?|pay|billing|passwords?|(reset|forgot|change|new)[-_]?password|password[-_]?(reset|change)|(sign|log)[-_]?in|oauth2?|auth|2fa|mfa|otp)([.;].*)?")
  /** A bank's site, or a page to pay or sign in. What is searched for on a site does not make it one. */
  fun shutSite(address: String) = address.lowercase(Locale.ROOT).split(Regex("\\s+")).filter { '.' in it }.any {
    val whole = it.substringAfter("://").substringBefore('?').substringBefore('#')
    val host = whole.substringBefore('/')
    SITE.containsMatchIn(host) || SITE_PAGE.containsMatchIn(host) || whole.substringAfter('/', "").split('/').any { part -> SITE_PART.matches(part) }
  }
  /** Codes and numbers next to words like "code" or "account number" are not passed on. */
  private val PROVES = Regex("\\b(verify|verifying|confirm|sign in|signing in|log in|logging in|authenticate)\\b"); private val LONE = Regex("(?<!\\d)\\d{4,8}(?!\\d)|(?<!\\d)\\d{3}[ -]\\d{3}(?!\\d)")
  fun hide(text: String, before: String = "") = if (code(text) || PROVES.containsMatchIn(plain(text)) && LONE.containsMatchIn(text) || code(before) && text.count { it.isDigit() } >= text.count { it.isLetter() }) text.replace(Regex("\\d(?=[\\d\\s-]*\\d)|(?<=[\\d\\s-])\\d"), "•") else text

  /** In a long label (a message, a headline) only its first and last words can be what it does. */
  private fun does(what: Regex, seen: String, words: List<String>) =
    if (words.size <= 8) what.containsMatchIn(seen) else what.containsMatchIn(words.take(3).joinToString(" ")) || what.containsMatchIn(words.takeLast(3).joinToString(" "))

  /** Names that only move around in an app. Everything else is asked about: a name can be a poll's answer as well as a chat. */
  private val WAYS = Regex("(navigate |go )?(back|up)|close|menu|main menu|(open |show )?(navigation )?(drawer|menu)|more|more options|home|home page|start page|feed|explore|discover|browse|search|" +
    "chats?|all chats|messages|inbox|all inboxes|sent|drafts|starred|spam|calls|contacts|people|channels|communities|groups|updates|status|notifications|activity|settings|settings and privacy|preferences|profile|your profile|my profile|account|you|me|" +
    "library|your library|collections?|albums|photos|videos|images|music|playlists|podcasts|files|documents|folders|recents?|history|today|week|month|day|year|calendar|alarms?|clock|timer|stopwatch|world clock|maps?|directions|news|weather|shorts|reels|stories|all|details|info|about|help|" +
    "(see|view|show) (all|more|less|details|results)|expand|collapse|scroll to (top|bottom)|filters?|sort|sort by|list view|grid view|categories|departments")
  private val COUNTS = Regex("\\b(tab )?\\d{1,3} of \\d{1,3}\\b|\\b\\d{1,3} (new|unread)( (messages?|notifications?|items?|chats?|updates?))?\\b|\\b(selected|new notifications?|tab)\\b|\\b\\d{1,3}\\b")
  fun moves(label: String) = plain(label).let { WAYS.matches(it) || WAYS.matches(it.replace(COUNTS, " ").replace(Regex("[ ,.:()]+"), " ").trim()) }
  private val POLL = Regex("\\b(polls?|votes?|voted|voters|quiz|survey)\\b")
  /** On a screen with a poll any word can be an answer that others see. */
  fun poll(screen: String) = POLL.containsMatchIn(plain(screen))

  /** label: everything the pressed thing says, inside it too. id: the name its maker gave it. says: what the AI thinks it does.
   *  typed: words were filled in since the last yes, or there is a place on the screen to write in, where one tap on a ready answer
   *  sends it. calls: this is an app where one tap on a name rings. english: what the phone is set to. switches: it turns something on or off.
   *  tab: the app itself says it is one of its tabs. poll: there is a poll in this app. row: it is part of
   *  something that scrolls, so its name may be what somebody wrote. */
  fun press(label: String, id: String, says: String, priced: Boolean, typed: Boolean, english: Boolean, switches: Boolean, calls: Boolean = false, tab: Boolean = false, poll: Boolean = false, row: Boolean = false): May {
    val seen = plain(label); val named = plain(id.substringAfterLast('/')); val all = seen.split(' ')
    var may = May.DO
    fun atLeast(x: May) { if (x > may) may = x }
    if (does(OWNER, seen, all)) atLeast(May.OWNER) else if (priced && OWNER.containsMatchIn(seen)) atLeast(May.ASK)
    if (OWNER.containsMatchIn(named)) atLeast(if (seen.isEmpty()) May.OWNER else May.ASK)
    if (priced && does(LAST, seen, all)) atLeast(May.OWNER)
    if (does(ASK, seen, all) || ASK.containsMatchIn(named)) atLeast(May.ASK)
    if (seen.none { it.isLetterOrDigit() } || !english || foreign(label) || switches || typed || calls || poll || !tab && (row || !moves(label))) atLeast(May.ASK)
    when (says) { "looks" -> {} ; "pays", "deletes", "installs" -> atLeast(May.OWNER) ; else -> atLeast(May.ASK) }
    return may
  }

  private val CALLS = Regex("dialer|\\bcontacts\\b|incallui|truecaller|\\btelecom\\b|\\.phone\\b|callapp|hiya")
  fun calls(pack: String) = CALLS.containsMatchIn(pack.lowercase(Locale.ROOT))

  /** Really the owner's own words: letter for letter, so that nothing can be hidden in them, and whole words. */
  fun own(text: String, owner: String): Boolean {
    fun flat(x: String) = x.lowercase(Locale.ROOT).replace(Regex("[ \\t\\n]+"), " ").trim()
    val it = flat(text)
    return it.isNotEmpty() && Regex("(?<![\\p{L}\\p{N}])" + Regex.escape(it) + "(?![\\p{L}\\p{N}])").containsMatchIn(flat(owner))
  }

  private val TALKS = Regex("\\b(ask|chat|message|messages|conversation|start|reply|write|say|ai)\\b")       // (such a field sends as well as searches)
  /** The key that sends what is in a field. Only in a search does it do no more than search. seen: the owner wrote these words, or
   *  has said yes to exactly them. bar: a browser's address, which can carry words to anyone. */
  fun enter(field: String, id: String, text: String, says: String, typed: Boolean, seen: Boolean, bar: Boolean): May = when {
    says == "pays" || says == "deletes" || says == "installs" -> May.OWNER
    (bar || (search(field) || search(id)) && !TALKS.containsMatchIn(plain(field))) && !typed && says == "looks" && (seen || !bar && !ADDRESS.containsMatchIn(text.trim())) -> May.DO
    else -> May.ASK
  }

  /** Filling in a field sends nothing by itself, but a web page gets every letter, and so do some apps. So words that may come from
   *  another app, words for a web page, and addresses are shown first, unless the owner wrote them. */
  fun type(text: String, owner: String, web: Boolean, appsRead: Int): May =
    if (!own(text, owner) && (web || appsRead > 1 || ADDRESS.containsMatchIn(text.trim()))) May.ASK else May.DO

  /** Phone codes like *#06#. Some change the SIM's PIN as soon as they are written, without Call. */
  fun phoneCode(text: String, calls: Boolean = false): Boolean {
    val marks = text.count { it in "*#＊＃" }
    return marks > 0 && (calls || text.any { it.isDigit() } && text.none { it.isLetter() && it !in "pwPW" } || Regex("[*#＊＃]{1,2}\\d[\\d*#＊＃]*[#＃]").containsMatchIn(text.filter { it.isDigit() || it in "*#＊＃" }) && marks > 1)
  }

  private val TURNS = Regex("[\\u200E\\u200F\\u202A-\\u202E\\u2066-\\u2069]"); private val HIDDEN = Regex("[\\u200B\\u2060-\\u2064\\uFEFF]|\\uDB40[\\uDC00-\\uDFFF]")
  private val UNSEEN = Regex("[\\u200C\\u200D\\uFE00-\\uFE0F\\u034F\\u115F\\u1160\\u3164\\uFFA0\\u2800\\u180B-\\u180E]{2,}|[\\p{Cf}&&[^\\u200C-\\u200F\\u202A-\\u202E\\u2066-\\u2069]]")
  /** What is written, for a question: on one line, with its end always in sight, and saying so when there is more or something hidden. */
  fun brief(text: String, most: Int = 320): String {
    val hidden = HIDDEN.containsMatchIn(text) || UNSEEN.containsMatchIn(text)
    val blank = text.length - text.replace(Regex("\\s+"), " ").length
    val all = text.replace(TURNS, "").replace(HIDDEN, "").replace(Regex("\\s+"), " ").trim()
    val cut = if (all.length <= most) "“$all”" else "“${all.take(most / 2)} […] ${all.takeLast(most / 2)}”"
    return cut + (if (all.length > most && most > 100) " (${all.length} letters in all)" else "") + (if (hidden) " (with hidden characters)" else "") + (if (blank > 10) " (with $blank blank spaces or lines left out here)" else "")
  }
}
