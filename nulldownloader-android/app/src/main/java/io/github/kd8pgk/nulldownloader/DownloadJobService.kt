package io.github.kd8pgk.nulldownloader

import android.app.job.JobParameters
import android.app.job.JobService

@android.annotation.TargetApi(34)
class DownloadJobService : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        Engine.init(applicationContext)
        setNotification(params, Notes.ID, Notes.build(this), JOB_END_NOTIFICATION_POLICY_REMOVE)
        KeepAlive.attach(this) { jobFinished(params, false) }
        return true
    }

    override fun onStopJob(params: JobParameters): Boolean {
        KeepAlive.detach()
        return Engine.queue.pending()
    }
}
