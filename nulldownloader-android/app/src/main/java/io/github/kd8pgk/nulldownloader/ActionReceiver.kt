package io.github.kd8pgk.nulldownloader

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

class ActionReceiver : BroadcastReceiver() {
    companion object {
        const val PAUSE_ALL = "io.github.kd8pgk.nulldownloader.PAUSE_ALL"
        const val RESUME_ALL = "io.github.kd8pgk.nulldownloader.RESUME_ALL"
    }

    override fun onReceive(context: Context, intent: Intent) {
        Engine.init(context)
        when (intent.action) {
            PAUSE_ALL -> Engine.queue.pauseAll()
            RESUME_ALL -> Engine.queue.resumeAll()
        }
        KeepAlive.refresh(context)
    }
}
