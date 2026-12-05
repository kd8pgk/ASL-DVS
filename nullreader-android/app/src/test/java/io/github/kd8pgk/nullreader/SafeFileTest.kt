package io.github.kd8pgk.nullreader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.file.Files

class SafeFileTest {
    @Test
    fun writesAtomicallyAndSetsDamagedAside() {
        val dir = Files.createTempDirectory("nr-safe").toFile()
        val f = SafeFile(dir, "x.json")
        assertTrue(f.write("one"))
        assertTrue(f.write("two"))
        assertEquals("two", f.file.readText())
        assertFalse(java.io.File(dir, "x.json.tmp").exists())
        f.setAside()
        assertFalse(f.file.exists())
        assertEquals("two", f.damaged.readText())
        dir.deleteRecursively()
    }
}
