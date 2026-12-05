package io.github.kd8pgk.nulldownloader

import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri

class FlagsProvider : ClosedProvider() {
    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, selectionArgs: Array<out String>?, sortOrder: String?): Cursor {
        val cursor = MatrixCursor(arrayOf("site"))
        val caller = callingPackage
        val c = context ?: return cursor
        if (caller == Signer.NULL_BROWSER && Signer.isOurs(c, caller, Signer.NULL_BROWSER_CERT)) {
            for (host in Offenders.take()) cursor.addRow(arrayOf(host))
        }
        return cursor
    }
}
