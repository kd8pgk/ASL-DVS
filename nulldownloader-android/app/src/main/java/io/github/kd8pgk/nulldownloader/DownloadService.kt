package io.github.kd8pgk.nulldownloader

import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder

class DownloadService : Service() {
    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        Engine.init(applicationContext)
        val n = Notes.build(this)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) startForeground(Notes.ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC) else startForeground(Notes.ID, n)
        KeepAlive.attach(this) {
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
        }
        return START_NOT_STICKY
    }

    override fun onTimeout(startId: Int, fgsType: Int) {
        Engine.queue.pauseAll()
        Engine.say("Android stopped the background download after its daily limit. Tap Resume all to carry on.")
        KeepAlive.detach()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        KeepAlive.detach()
        super.onDestroy()
    }
}
