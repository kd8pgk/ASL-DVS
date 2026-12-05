function kindOfMime(mime) {
  const m = String(mime || '').toLowerCase().split(';')[0].trim();
  if (m === 'application/pdf' || m === 'application/x-pdf') return 'pdf';
  if (m.startsWith('audio/')) return 'audio';
  if (m.startsWith('video/')) return 'video';
  return null;
}

function safeName(name) {
  const n = String(name || '').replace(/[\\/\0]/g, '_').replace(/^\.+/, '').replace(/[^\w.\- ()[\]]/g, '_').slice(-120);
  return n || 'file';
}

function question(name, host) {
  return `Send ${safeName(name).slice(0, 60)} from ${host || 'this site'} to Null Downloader? It opens and asks before it downloads anything.`;
}

module.exports = { kindOfMime, safeName, question };
