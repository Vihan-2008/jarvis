package app.jarvis.hands

import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Binder
import android.os.IBinder
import org.json.JSONObject

const val PHONE = "app.jarvis.phone"

/** The only way in: JARVIS's own phone app, signed with the same key as this one, asks for one step at a time. */
class Door : Service() {
  private val hands = object : IHands.Stub() {
    override fun ask(step: String?, said: ISaid?) {
      if (said == null || !isJarvis(this@Door, Binder.getCallingUid())) return
      val answer = { x: JSONObject -> try { said.said(x.toString()) } catch (_: Exception) { } }
      val asked = try { JSONObject(step ?: "") } catch (_: Exception) { return answer(JSONObject().put("error", "That step could not be read.")) }
      val service = HandsService.now ?: return answer(JSONObject().put("off", true))
      if (asked.optString("do") == "begin") try { said.asBinder().linkToDeath({ service.stop("JARVIS closed") }, 0) } catch (_: Exception) { return }
      service.take(asked, answer)
    }
  }
  override fun onBind(intent: Intent?): IBinder = hands
  override fun onUnbind(intent: Intent?): Boolean { HandsService.now?.stop("JARVIS closed"); return false }       // (also when JARVIS dies)
}

fun isJarvis(context: Context, uid: Int): Boolean {
  val apps = context.packageManager
  return apps.getPackagesForUid(uid)?.toList() == listOf(PHONE) && apps.checkSignatures(uid, android.os.Process.myUid()) == PackageManager.SIGNATURE_MATCH
}
