package io.github.kd8pgk.nulldownloader

import android.app.Activity
import android.content.Intent
import android.os.Bundle

class HandOffActivity : Activity() {
    companion object {
        const val EXTRA_SIGNIN = "io.github.kd8pgk.nulldownloader.extra.SIGNIN"
        const val EXTRA_QUIET = "io.github.kd8pgk.nulldownloader.extra.QUIET"
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Engine.init(this)
        val i = intent
        val caller = callingPackage
        val trusted = caller == Signer.NULL_BROWSER && Signer.isOurs(this, caller, Signer.NULL_BROWSER_CERT)
        val raw = i?.getStringExtra(EXTRA_SIGNIN)
        i?.removeExtra(EXTRA_SIGNIN)
        if (!trusted) {
            Engine.say("A link with a sign-in came from an app that is not Null Browser Mobile (or not signed with its key), so it was refused.")
        } else {
            val links = Links.shared(i?.getStringExtra(Intent.EXTRA_TEXT)).take(1)
            val (s, why) = if (raw == null) null to "" else Signins.clean("Cookie", raw)
            Engine.offer(links, "Null Browser", if (s != null) s.second else null)
            if (s == null && why.isNotEmpty()) Engine.say("The sign-in from Null Browser was not taken ($why) The link waits without it.")
        }
        setResult(if (trusted) RESULT_OK else RESULT_CANCELED)
        if (!(trusted && i?.getBooleanExtra(EXTRA_QUIET, false) == true)) startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP))
        finish()
    }
}
