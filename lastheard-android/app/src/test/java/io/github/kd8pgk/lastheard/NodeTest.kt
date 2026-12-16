package io.github.kd8pgk.lastheard

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NodeTest {

    @Test
    fun origin_brackets_an_ipv6_host_and_follows_the_scheme() {
        assertEquals("https://[::1]:8992", Node("a", "n", "::1", 8992, true).origin)
        assertEquals("http://node.local:8992", Node("a", "n", "node.local", 8992, false).origin)
    }

    @Test
    fun title_falls_back_to_the_host_when_unnamed() {
        assertEquals("10.0.0.5", Node("a", "", "10.0.0.5", 8992, true).title)
        assertEquals("pi", Node("a", "pi", "10.0.0.5", 8992, true).title)
    }

    @Test
    fun host_check_accepts_names_and_addresses_only() {
        listOf("node.local", "192.168.1.10", "fe80::1", "pi-node").forEach {
            assertTrue(it, Node.validHost(it))
        }
        listOf("", "bad host", "-x", "a/b", "http://x").forEach {
            assertFalse(it, Node.validHost(it))
        }
    }

    @Test
    fun a_web_address_without_a_port_leaves_the_port_to_the_form() {
        assertEquals(Triple("node.local", null, true), Node.parseAddress("https://node.local"))
        assertEquals(Triple("192.168.1.5", null, false), Node.parseAddress("  HTTP://192.168.1.5/  "))
    }

    @Test
    fun a_web_address_keeps_its_port_and_drops_path_and_query() {
        assertEquals(Triple("pi.local", 8992, true), Node.parseAddress("https://pi.local:8992/?tab=asl3#x"))
        assertEquals(Triple("::1", 9000, true), Node.parseAddress("https://[::1]:9000/"))
        assertEquals(Triple("fe80::1", null, true), Node.parseAddress("https://[fe80::1]"))
    }

    @Test
    fun a_plain_address_leaves_the_port_and_scheme_to_the_form() {
        assertEquals(Triple("pi.local", null, null), Node.parseAddress("pi.local"))
        assertEquals(Triple("fe80::1", null, null), Node.parseAddress("fe80::1"))
        assertEquals(Triple("pi.local", 8992, null), Node.parseAddress("pi.local:8992"))
    }

    @Test
    fun another_scheme_is_not_read_as_an_address() {
        assertFalse(Node.validHost(Node.parseAddress("file:///etc/passwd").first))
        assertFalse(Node.validHost(Node.parseAddress("javascript:alert(1)").first))
    }

    @Test
    fun only_web_links_leave_the_app() {
        assertTrue(Node.isWeb("https"))
        assertTrue(Node.isWeb("HTTP"))
        assertFalse(Node.isWeb("intent"))
        assertFalse(Node.isWeb("file"))
        assertFalse(Node.isWeb(null))
    }

    @Test
    fun the_defaults_are_the_tools_port_and_https() {
        assertEquals(8992, Node.DEFAULT_PORT)
    }
}
