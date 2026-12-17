package io.github.kd8pgk.nodetalker

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LastHeardLinkTest {
    private val home = Node("a", "pi", "192.168.1.20", 8993, true, pin = "AA", lanPin = "LL")

    @Test
    fun the_target_is_the_node_host_on_the_announced_port() {
        val t = LastHeardLink.target(home, 8992, true)!!
        assertEquals("https://192.168.1.20:8992", t.origin)
        assertEquals("http://[fe80::1]:8992", LastHeardLink.target(home.copy(host = "fe80::1"), 8992, false)!!.origin)
    }

    @Test
    fun no_target_away_or_on_a_bad_port() {
        assertNull(LastHeardLink.target(home.copy(viaAway = true), 8992, true))
        assertNull(LastHeardLink.target(home, 0, true))
        assertNull(LastHeardLink.target(home, 70000, true))
        assertNull(LastHeardLink.target(home, 8993, true))
        assertFalse(LastHeardLink.usable(home.copy(viaAway = true)))
        assertTrue(LastHeardLink.usable(home))
    }

    @Test
    fun only_its_own_origin_matches() {
        val t = LastHeardLink.target(home, 8992, true)!!
        assertTrue(t.matches("https", "192.168.1.20", 8992))
        assertTrue(t.matches("HTTPS", "192.168.1.20", 8992))
        assertFalse(t.matches("http", "192.168.1.20", 8992))
        assertFalse(t.matches("https", "192.168.1.20", 8993))
        assertFalse(t.matches("https", "192.168.1.21", 8992))
        assertFalse(t.matches("https", "192.168.1.20", -1))
        assertFalse(t.matches(null, "192.168.1.20", 8992))
        val v6 = LastHeardLink.target(home.copy(host = "fe80::1"), 443, true)!!
        assertTrue(v6.matches("https", "[fe80::1]", -1))
    }

    @Test
    fun a_known_certificate_needs_no_question() {
        assertEquals(LastHeardLink.Trust.PROCEED, LastHeardLink.trust(home, home, "AA"))
        assertEquals(LastHeardLink.Trust.PROCEED, LastHeardLink.trust(home, home, "LL"))
        assertEquals(LastHeardLink.Trust.PROCEED, LastHeardLink.trust(home, home.copy(lhPin = "LH"), "LH"))
        assertEquals(LastHeardLink.Trust.ASK, LastHeardLink.trust(home, home, "NEW"))
        assertEquals(LastHeardLink.Trust.REFUSE, LastHeardLink.trust(home, home, ""))
    }

    @Test
    fun on_the_lan_route_an_unknown_certificate_is_refused() {
        val lan = home.copy(lanIp = "10.0.0.5").useLan()
        assertTrue(lan.viaLan)
        assertEquals("10.0.0.5", LastHeardLink.target(lan, 8992, true)!!.host)
        assertEquals(LastHeardLink.Trust.REFUSE, LastHeardLink.trust(lan, home, "NEW"))
        assertEquals(LastHeardLink.Trust.PROCEED, LastHeardLink.trust(lan, home.copy(lhPin = "LH"), "LH"))
    }
}
