package io.github.kd8pgk.nullbrowser

object DlScripts {
    const val SCAN_JS = """(function scanFn(E, D, doc) {
  var seen = {};
  var media = [];
  var strong = [];
  var weak = [];
  var visited = 0;
  var nodes = doc.querySelectorAll('a[href],audio,video,source,img,object,embed');
  function ext(p) {
    var m = /\.([A-Za-z][A-Za-z0-9]{1,4})${'$'}/.exec(p);
    return m ? m[1].toLowerCase() : '';
  }
  function take(arr, cap, href, name, type, isMedia) {
    if (!href || typeof href !== 'string' || href.length > 4096 || arr.length >= cap) return;
    var u;
    try {
      u = new URL(href, doc.baseURI);
    } catch (e) {
      return;
    }
    if (u.protocol !== 'https:' && u.protocol !== 'http:') return;
    u.hash = '';
    if (seen[u.href]) return;
    seen[u.href] = 1;
    arr.push({ href: u.href, name: name || '', type: type || '', media: isMedia });
  }
  for (var i = 0; i < nodes.length && visited < 20000; i++) {
    var e = nodes[i];
    visited++;
    var tag = String(e.tagName || '').toUpperCase();
    if (tag === 'A') {
      var h = e.href;
      var dn = e.getAttribute('download') || '';
      var ty = e.getAttribute('type') || '';
      var p = '';
      var q = '';
      try {
        var uu = new URL(h);
        p = uu.pathname;
        q = uu.search;
      } catch (err) {
        continue;
      }
      var x = ext(p);
      var hinted = E.indexOf(x) >= 0 || Boolean(dn) || Boolean(ty);
      if (!hinted && q) {
        var vals = Array.from(uu.searchParams.values());
        for (var k = 0; k < vals.length && !hinted; k++) hinted = E.indexOf(ext(vals[k].split(/[?#]/)[0])) >= 0;
      }
      if (hinted) take(strong, 1000, h, dn, ty, false);
      else if (!x || D.indexOf(x) >= 0 || q) take(weak, 400, h, '', '', false);
      continue;
    }
    var inLink = typeof e.closest === 'function' && Boolean(e.closest('a[href]'));
    if (inLink && (tag === 'IMG' || tag === 'SOURCE')) continue;
    var ts = e.getAttribute('type') || '';
    take(media, 600, e.currentSrc || e.src || e.data || '', '', ts, true);
    if (tag === 'IMG' || tag === 'SOURCE') {
      var ss = e.getAttribute('srcset') || '';
      var parts = ss.split(',');
      for (var j = 0; j < parts.length && j < 20; j++) take(media, 600, parts[j].trim().split(/\s+/)[0], '', '', true);
    }
    if (tag === 'VIDEO' && !inLink) take(media, 600, e.poster || '', '', '', true);
  }
  return { items: media.concat(strong, weak), visited: visited };
})(["pdf","mp3","wav","webm","mp4","jpg","jpeg","mpeg","mpg","webp","png","gif"],["php","asp","aspx","jsp","cgi","do","action","pl","py","cfm","ashx","axd"],document)"""
}
