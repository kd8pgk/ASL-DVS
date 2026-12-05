package io.github.kd8pgk.nulldownloader

import android.app.NotificationManager
import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Build

object KeepAlive {
    const val JOB_ID = 4401
    private val lock = Object()
    @Volatile private var starting = false
    @Volatile private var attached = false
    private var gen = 0
    @Volatile var visible = false

    fun poke(c: Context) {
        if (attached || starting || !visible) return
        if (!Engine.queue.pending()) return
        start(c)
    }

    fun start(c: Context) {
        synchronized(lock) {
            if (attached || starting) return
            starting = true
        }
        val ok = try {
            if (Build.VERSION.SDK_INT >= 34) scheduleJob(c) else {
                c.startForegroundService(Intent(c, DownloadService::class.java))
                true
            }
        } catch (e: Exception) {
            false
        }
        if (!ok) starting = false
    }

    @android.annotation.TargetApi(34)
    private fun scheduleJob(c: Context): Boolean {
        val js = c.getSystemService(JobScheduler::class.java) ?: return false
        val info = JobInfo.Builder(JOB_ID, ComponentName(c, DownloadJobService::class.java))
            .setUserInitiated(true)
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
            .build()
        return js.schedule(info) == JobScheduler.RESULT_SUCCESS
    }

    fun attach(c: Context, onDone: () -> Unit) {
        val mine: Int
        synchronized(lock) {
            gen += 1
            mine = gen
            attached = true
            starting = false
        }
        val nm = c.getSystemService(NotificationManager::class.java)
        Thread({
            var idle = 0
            var tick = 0
            while (true) {
                synchronized(lock) { if (gen != mine) { Hold.release(); return@Thread } }
                if (Engine.queue.pending()) idle = 0 else idle += 1
                if (idle >= 2) break
                if (tick++ % 30 == 0) Hold.renew(c)
                try {
                    nm?.notify(Notes.ID, Notes.build(c))
                } catch (e: Exception) {
                }
                Thread.sleep(1000)
            }
            synchronized(lock) {
                if (gen != mine) return@Thread
                attached = false
            }
            Hold.release()
            Engine.flush()
            onDone()
        }, "null-downloader-keepalive").apply {
            isDaemon = true
            start()
        }
    }

    fun detach() {
        Hold.release()
        synchronized(lock) {
            gen += 1
            attached = false
            starting = false
        }
    }

    fun refresh(c: Context) {
        if (attached) {
            try {
                c.getSystemService(NotificationManager::class.java)?.notify(Notes.ID, Notes.build(c))
            } catch (e: Exception) {
            }
        }
    }
}
