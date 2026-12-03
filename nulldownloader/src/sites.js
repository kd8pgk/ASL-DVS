const G = require('./gutenberg');
const LV = require('./librivox');
const CM = require('./commons');
const AR = require('./archive');

const NOT_ALLOWED = [
  { hosts: ['youtube.com', 'youtu.be', 'youtube-nocookie.com'], name: 'YouTube', hint: 'If it is your own video, use the Download button in YouTube Studio, or Google Takeout.' },
  { hosts: ['netflix.com'], name: 'Netflix', hint: '' },
  { hosts: ['spotify.com', 'scdn.co'], name: 'Spotify', hint: '' },
  { hosts: ['disneyplus.com'], name: 'Disney+', hint: '' },
  { hosts: ['primevideo.com'], name: 'Prime Video', hint: '' },
  { hosts: ['hulu.com'], name: 'Hulu', hint: '' },
  { hosts: ['max.com', 'hbomax.com'], name: 'Max', hint: '' },
  { hosts: ['tiktok.com'], name: 'TikTok', hint: '' },
  { hosts: ['twitch.tv'], name: 'Twitch', hint: '' },
];

function hostOf(url) {
  try {
    return new URL(url).hostname.toLowerCase();
  } catch {
    return '';
  }
}

function notAllowed(url) {
  const h = hostOf(url);
  if (!h) return null;
  for (const s of NOT_ALLOWED) {
    if (s.hosts.some((x) => h === x || h.endsWith(`.${x}`))) return { name: s.name, message: `${s.name} does not allow downloads outside its own apps, so Null Downloader leaves it alone.${s.hint ? ` ${s.hint}` : ''}` };
  }
  return null;
}

function match(url) {
  return G.match(url) || LV.match(url) || CM.match(url) || AR.match(url) || null;
}

module.exports = { NOT_ALLOWED, notAllowed, match };
