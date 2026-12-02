package io.github.kd8pgk.nulldownloader

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import java.util.Locale

object Notes {
    const val CHANNEL = "downloads"
    const val ID = 1

    fun channel(c: Context) {
        val ch = NotificationChannel(CHANNEL, c.getString(R.string.channel_name), NotificationManager.IMPORTANCE_LOW)
        ch.description = c.getString(R.string.channel_desc)
        ch.setShowBadge(false)
        c.getSystemService(NotificationManager::class.java)?.createNotificationChannel(ch)
    }

    fun size(n: Long): String = when {
        n >= 1024L * 1024 * 1024 -> String.format(Locale.US, "%.2f GB", n / (1024.0 * 1024 * 1024))
        n >= 1024L * 1024 -> String.format(Locale.US, "%.1f MB", n / (1024.0 * 1024))
        n >= 1024 -> String.format(Locale.US, "%.0f KB", n / 1024.0)
        else -> "$n B"
    }

    private fun action(c: Context, what: String, code: Int): PendingIntent {
        val i = Intent(c, ActionReceiver::class.java).setAction(what)
        return PendingIntent.getBroadcast(c, code, i, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    const val EPISODES_ID = 2

    fun newEpisodes(c: Context, n: Int, show: String) {
        val open = PendingIntent.getActivity(c, 3, Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val note = Notification.Builder(c, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_download)
            .setContentTitle("$n new episode${if (n == 1) "" else "s"} of $show")
            .setContentText("Queued. Open Null Downloader to download them.")
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        try {
            c.getSystemService(NotificationManager::class.java)?.notify(EPISODES_ID, note)
        } catch (e: Exception) {
        }
    }

    fun build(c: Context): Notification {
        val q = Engine.queue
        val cur = q.current()
        val hold = q.holdReason()
        val open = PendingIntent.getActivity(c, 0, Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val b = Notification.Builder(c, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_download)
            .setContentIntent(open)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setShowWhen(false)
        when {
            q.isStopped() -> b.setContentTitle("Paused").setContentText("Tap Resume all to carry on.")
            hold.isNotEmpty() -> b.setContentTitle("Waiting").setContentText(hold.replaceFirstChar { it.uppercase() })
            cur != null -> {
                val j = cur.job
                val got = size(j.got) + if (j.total > 0) " of " + size(j.total) else ""
                val rate = if (j.rate > 0) " · " + Slow.rateLabel(j.rate.toDouble()) else ""
                val retry = if (j.retryReason.isNotEmpty()) " · " + j.retryReason else ""
                b.setContentTitle(cur.name).setContentText(got + rate + retry)
                if (j.total > 0) b.setProgress(1000, (j.got * 1000 / j.total).toInt().coerceIn(0, 1000), false) else b.setProgress(0, 0, true)
            }
            else -> b.setContentTitle("Null Downloader").setContentText("Next file starting…")
        }
        if (q.isStopped()) b.addAction(Notification.Action.Builder(null, "Resume all", action(c, ActionReceiver.RESUME_ALL, 2)).build())
        else b.addAction(Notification.Action.Builder(null, "Pause all", action(c, ActionReceiver.PAUSE_ALL, 1)).build())
        return b.build()
    }
}
