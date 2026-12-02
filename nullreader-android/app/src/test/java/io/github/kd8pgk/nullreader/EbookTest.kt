package io.github.kd8pgk.nullreader

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class EbookTest {
    private fun kinds(d: Doc) = d.blocks.map { it.t }

    @Test
    fun anEpubReadsInSpineOrderWithTitle() {
        val buf = Fixtures.epub(listOf("<h1>One</h1><p>First <b>bold</b> and <i>slanted</i> text.</p>", "<h2>Two</h2><p>Second chapter.</p><ul><li>a</li><li>b</li></ul>"))
        val d = Ebook.readEpub(buf)
        assertEquals("A Test Book", d.title)
        assertEquals(listOf("h", "p", "hr", "h", "p", "li", "li"), kinds(d))
        assertTrue(d.text.contains("First bold and slanted text."))
        val p = d.blocks[1]
        assertTrue(p.runs!!.any { it.text == "bold" && it.b })
        assertTrue(p.runs!!.any { it.text == "slanted" && it.i })
        assertEquals(d.text.indexOf("Two"), d.blocks[3].at)
        assertEquals("•", d.blocks[5].mark)
    }

    @Test
    fun anEpubPictureIsCheckedByItsBytes() {
        val good = Fixtures.epub(listOf("<p>x</p><img src=\"../img/a.png\" alt=\"A cat\"/>"), extra = listOf("OEBPS/img/a.png" to Fixtures.png()))
        val d = Ebook.readEpub(good)
        val img = d.blocks.first { it.t == "img" }
        assertEquals("A cat", img.alt)
        assertArrayEquals(Fixtures.png(), img.image)
        val bad = Fixtures.epub(listOf("<p>x</p><img src=\"../img/a.png\" alt=\"A cat\"/>"), extra = listOf("OEBPS/img/a.png" to "MZ not a picture".toByteArray()))
        val d2 = Ebook.readEpub(bad)
        assertTrue(d2.blocks.none { it.t == "img" })
        assertTrue(d2.text.contains("[A cat]"))
    }

    @Test
    fun drmIsRefusedButFontObfuscationIsNot() {
        val drm = "<encryption xmlns=\"urn:oasis:names:tc:opendocument:xmlns:container\"><EncryptedData xmlns=\"http://www.w3.org/2001/04/xmlenc#\"><EncryptionMethod Algorithm=\"http://www.w3.org/2001/04/xmlenc#aes128-cbc\"/></EncryptedData></encryption>"
        try {
            Ebook.readEpub(Fixtures.epub(listOf("<p>x</p>"), encryption = drm))
            fail()
        } catch (e: BookError) {
            assertTrue(e.message!!.contains("DRM"))
        }
        val fonts = "<encryption><EncryptedData><EncryptionMethod Algorithm=\"http://www.idpf.org/2008/embedding\"/></EncryptedData></encryption>"
        assertEquals(1, Ebook.readEpub(Fixtures.epub(listOf("<p>x</p>"), encryption = fonts)).blocks.size)
    }

    @Test
    fun relativePathsStayInsideTheBook() {
        assertEquals("OEBPS/img/a.png", Ebook.resolve("OEBPS/text/c0.xhtml", "../img/a.png"))
        assertEquals("", Ebook.resolve("OEBPS/text/c0.xhtml", "../../../etc/passwd"))
        assertEquals("", Ebook.resolve("a/b.xhtml", "https://example.org/x.png"))
        assertEquals("a/my file.png", Ebook.resolve("a/b.xhtml", "my%20file.png#frag"))
    }

    @Test
    fun naturalOrderSortsNumbers() {
        val sorted = listOf("p10.jpg", "p2.jpg", "p1.jpg", "P3.jpg").sortedWith { a, b -> Ebook.naturalCompare(a, b) }
        assertEquals(listOf("p1.jpg", "p2.jpg", "P3.jpg", "p10.jpg"), sorted)
    }

    @Test
    fun fictionBookReadsSectionsPoemsAndPictures() {
        val b64 = java.util.Base64.getEncoder().encodeToString(Fixtures.png())
        val xml = "<?xml version=\"1.0\" encoding=\"utf-8\"?><FictionBook><description><title-info><book-title>My FB2</book-title><coverpage><image href=\"#c.png\"/></coverpage></title-info></description><body><section><title><p>Chapter</p><p>One</p></title><p>Hello <emphasis>there</emphasis>.</p><poem><stanza><v>line a</v><v>line b</v></stanza></poem><epigraph><p>quoted</p></epigraph></section></body><binary id=\"c.png\" content-type=\"image/png\">$b64</binary></FictionBook>"
        val d = Ebook.readFb2(xml.toByteArray())
        assertEquals("My FB2", d.title)
        assertEquals(listOf("img", "h", "p", "v", "q"), kinds(d))
        assertEquals("Chapter — One", Blocks.plain(d.blocks[1]))
        assertEquals("line a\nline b", Blocks.plain(d.blocks[3]))
        val zipped = Fixtures.zip("book.fb2" to xml.toByteArray())
        assertEquals("My FB2", Ebook.readFb2(zipped).title)
    }

    @Test
    fun odtReadsHeadingsListsAndBold() {
        val content = "<office:document-content xmlns:office=\"o\" xmlns:text=\"t\" xmlns:style=\"s\"><office:automatic-styles><style:style style:name=\"B\" style:family=\"text\"><style:text-properties fo:font-weight=\"bold\"/></style:style></office:automatic-styles><office:body><office:text><text:h text:outline-level=\"2\">Heading</text:h><text:p>Plain <text:span text:style-name=\"B\">bold</text:span> text<text:s text:c=\"2\"/>here.</text:p><text:list><text:list-item><text:p>item</text:p></text:list-item></text:list></office:text></office:body></office:document-content>"
        val buf = Fixtures.zip("mimetype" to "application/vnd.oasis.opendocument.text".toByteArray(), "content.xml" to content.toByteArray(), "meta.xml" to "<m><dc:title>Doc Title</dc:title></m>".toByteArray())
        val d = Ebook.readOdt(buf)
        assertEquals("Doc Title", d.title)
        assertEquals(listOf("h", "p", "li"), kinds(d))
        assertEquals(2, d.blocks[0].level)
        assertTrue(d.blocks[1].runs!!.any { it.text == "bold" && it.b })
        assertTrue(d.text.contains("text  here."))
    }

    @Test
    fun docxReadsHeadingsBoldAndTables() {
        val styles = "<w:styles xmlns:w=\"w\"><w:style w:styleId=\"Heading1\"><w:name w:val=\"heading 1\"/></w:style></w:styles>"
        val doc = "<w:document xmlns:w=\"w\"><w:body><w:p><w:pPr><w:pStyle w:val=\"Heading1\"/></w:pPr><w:r><w:t>Big</w:t></w:r></w:p><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>bold</w:t></w:r><w:r><w:t xml:space=\"preserve\"> plain</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>a</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>b</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>"
        val buf = Fixtures.zip("word/document.xml" to doc.toByteArray(), "word/styles.xml" to styles.toByteArray(), "docProps/core.xml" to "<c><dc:title>Word Title</dc:title></c>".toByteArray())
        val d = Ebook.readDocx(buf)
        assertEquals("Word Title", d.title)
        assertEquals(listOf("h", "p", "row"), kinds(d))
        assertTrue(d.blocks[1].runs!!.first().b)
        assertEquals("a | b", Blocks.plain(d.blocks[2]))
    }

    @Test
    fun cbzListsPagesInOrderAndIsMarkedAsAComic() {
        val buf = Fixtures.zip("p10.png" to Fixtures.png(), "p2.png" to Fixtures.png(), "p1.png" to Fixtures.png(), "readme.txt" to "x".toByteArray())
        val d = Ebook.readCbz(buf)
        assertTrue(d.comic)
        assertEquals(listOf("h", "img", "h", "img", "h", "img"), kinds(d))
        assertEquals("Page 1", Blocks.plain(d.blocks[0]))
        assertEquals("page 1", d.blocks[1].alt)
        assertEquals("cbz", Ebook.zipKind(buf, ""))
    }

    @Test
    fun rtfReadsParagraphsStylesAndUnicode() {
        val rtf = "{\\rtf1\\ansi\\ansicpg1252{\\fonttbl{\\f0 Arial;}}{\\info{\\title My RTF}}\\pard Hello {\\b bold} and {\\i slanted}\\par \\pard caf\\'e9 \\u8364? done\\par}"
        val d = Rtf.readRtf(rtf.toByteArray(Charsets.ISO_8859_1))
        assertEquals("My RTF", d.title)
        assertEquals(2, d.blocks.size)
        assertEquals("Hello bold and slanted", Blocks.plain(d.blocks[0]))
        assertTrue(d.blocks[0].runs!!.any { it.text == "bold" && it.b })
        assertEquals("café € done", Blocks.plain(d.blocks[1]))
    }

    @Test
    fun rtfRefusesTooDeepNesting() {
        try {
            Rtf.readRtf(("{\\rtf1" + "{".repeat(500)).toByteArray())
            fail()
        } catch (e: BookError) {
            assertTrue(e.message!!.contains("deeply"))
        }
    }

    @Test
    fun mobiReadsPlainAndPalmdocText() {
        val html = "<html><body><h1>Title</h1><p>Some <b>text</b> here.</p></body></html>"
        val d = Mobi.readMobi(Fixtures.mobi(html))
        assertEquals(listOf("h", "p"), kinds(d))
        assertEquals("Some text here.", Blocks.plain(d.blocks[1]))
        assertEquals("abc", String(Mobi.palmdoc(byteArrayOf(0x61, 0x62, 0x63))))
        assertEquals("a b", String(Mobi.palmdoc(byteArrayOf(0x61, 0xe2.toByte()))))
        assertEquals("abcabc", String(Mobi.palmdoc(byteArrayOf(0x61, 0x62, 0x63, 0x80.toByte(), 0x18))))
    }

    @Test
    fun mobiRefusesDrm() {
        try {
            Mobi.readMobi(Fixtures.mobi("<p>x</p>", 1, 2))
            fail()
        } catch (x: BookError) {
            assertTrue(x.message!!.contains("DRM"))
        }
        assertFalse(Mobi.isMobi(ByteArray(100)))
    }

    @Test
    fun mobiReadsHuffmanCompressedText() {
        val coded = ("<body><h1>Title</h1>\u0002\u0001cat \u0003</p></body>").toByteArray(Charsets.ISO_8859_1)
        val d = Mobi.readMobi(Fixtures.mobiHuffman(coded))
        assertEquals(listOf("h", "p"), kinds(d))
        assertEquals("Title", Blocks.plain(d.blocks[0]))
        assertEquals("the cat ab", Blocks.plain(d.blocks[1]))
    }

    @Test
    fun aDamagedHuffmanBookIsRefused() {
        val coded = "<p>x</p>".toByteArray()
        val good = Fixtures.mobiHuffman(coded)
        val bad = good.copyOf()
        val at = String(bad, Charsets.ISO_8859_1).indexOf("HUFF")
        bad[at] = 'X'.code.toByte()
        try {
            Mobi.readMobi(bad)
            fail()
        } catch (x: BookError) {
            assertTrue(x.message!!.contains("damaged"))
        }
        val noRecords = Fixtures.mobi("", 17480)
        try {
            Mobi.readMobi(noRecords)
            fail()
        } catch (x: BookError) {
            assertTrue(x.message!!.contains("damaged"))
        }
    }

    @Test
    fun trailingBytesAndBase32() {
        assertEquals(3, Mobi.base32("03"))
        assertEquals(33, Mobi.base32("11"))
        assertEquals(-1, Mobi.base32("!"))
        assertEquals(0, Mobi.trailingSize(byteArrayOf(1, 2, 3), 0))
    }

    @Test
    fun zipsAreReadWithTheirLimits() {
        val stored = Fixtures.zip("a/b.txt" to "hello".toByteArray(), stored = true)
        val z = ZipArchive.open(stored)
        assertEquals("hello", z.text("a/b.txt"))
        assertEquals("hello", z.text("./a\\b.txt"))
        assertNull(z.read("missing"))
        val deflated = ZipArchive.open(Fixtures.zip("x.txt" to "z".repeat(5000).toByteArray()))
        assertEquals(5000, deflated.read("x.txt")!!.size)
        try {
            ZipArchive.open(Fixtures.zip("x.txt" to ByteArray(2000))).read("x.txt", 100)
            fail()
        } catch (e: BookError) {
            assertTrue(e.message!!.contains("too large"))
        }
        try {
            ZipArchive.open("PK\u0003\u0004 not really a zip file at all..".toByteArray())
            fail()
        } catch (e: BookError) {
            assertTrue(e.message!!.contains("cut short"))
        }
    }

    @Test
    fun anEncryptedZipEntryIsRefused() {
        val buf = Fixtures.zip("a.txt" to "hello".toByteArray())
        val cd = String(buf, Charsets.ISO_8859_1).indexOf("PK\u0001\u0002")
        buf[cd + 8] = (buf[cd + 8].toInt() or 1).toByte()
        try {
            ZipArchive.open(buf).read("a.txt")
            fail()
        } catch (e: BookError) {
            assertTrue(e.message!!.contains("encrypted"))
        }
    }

    @Test
    fun htmlHandlesEntitiesHiddenPartsAndPre() {
        val blocks = Html.htmlToBlocks("<html><head><title>no</title></head><body><p>Fish &amp; chips&nbsp;&#169;</p><p style=\"display:none\">hidden</p><script>alert(1)</script><pre>a\n b</pre><blockquote><p>quote</p></blockquote><a href=\"javascript:x\">js</a> <a href=\"https://e.org\">web</a></body></html>")
        val text = blocks.joinToString("|") { Blocks.plain(it) }
        assertTrue(text.contains("Fish & chips ©"))
        assertFalse(text.contains("hidden"))
        assertFalse(text.contains("alert"))
        assertEquals("pre", blocks.first { it.t == "pre" }.t)
        assertTrue(blocks.any { it.t == "q" })
        val links = blocks.flatMap { it.runs ?: emptyList() }.filter { it.link.isNotEmpty() }
        assertEquals(listOf("https://e.org"), links.map { it.link })
    }

    @Test
    fun xmlDoesNotExpandCustomEntities() {
        val doc = Xml.parse("<!DOCTYPE x [<!ENTITY e \"boom\">]><x>&e; &amp;</x>")
        assertEquals("&e; &", Xml.textOf(doc))
    }

    @Test
    fun imageMagicIsChecked() {
        assertTrue(Blocks.isImage(Fixtures.png()))
        assertTrue(Blocks.isImage(byteArrayOf(0xff.toByte(), 0xd8.toByte(), 0xff.toByte(), 0xe0.toByte())))
        assertFalse(Blocks.isImage("MZ......".toByteArray()))
        assertNull(Images().take("<html>".toByteArray()))
    }

    @Test
    fun loaderOpensABookAndKeepsItsOffsets() {
        val r = Loader.fromBytes(Fixtures.epub(listOf("<h1>One</h1><p>Body text.</p>")), "/books/test.epub")
        val b = r.book!!
        assertEquals("rich", b.kind)
        assertEquals("EPUB", b.encoding)
        assertEquals("test.epub", b.name)
        assertEquals("A Test Book", b.title)
        val f = Loader.layout(b, false)
        assertEquals(listOf("h", "p"), f.blocks.map { it.t })
        assertEquals("l", Loader.layout(b, true).blocks[0].t)
        assertEquals("rtf", Loader.richKind("{\\rtf1 x}".toByteArray(), "a.txt"))
        assertEquals("fb2", Loader.richKind("<FictionBook></FictionBook>".toByteArray(), "a.xml"))
    }

    @Test
    fun aComicIgnoresAsWritten() {
        val b = Loader.fromBytes(Fixtures.zip("1.png" to Fixtures.png()), "c.cbz").book!!
        assertTrue(b.comic)
        assertEquals("h", Loader.layout(b, true).blocks[0].t)
    }
}
