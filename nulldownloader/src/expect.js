const HEX = /(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])/g;
const PLAIN = /^[0-9a-f]{64}$/;

function valid(s) {
  return PLAIN.test(String(s || ''));
}

function parse(text) {
  if (typeof text !== 'string' || text.length > 2000) return '';
  const found = new Set((text.match(HEX) || []).map((x) => x.toLowerCase()));
  return found.size === 1 ? [...found][0] : '';
}

function fromGitHub(digest) {
  if (typeof digest !== 'string') return '';
  const s = digest.trim();
  if (!/^sha256:/i.test(s)) return '';
  const h = s.slice(7).toLowerCase();
  return valid(h) ? h : '';
}

function judge(v, sha, expect) {
  if (!expect || !sha) return v;
  if (sha === expect) return { ...v, reason: `${v.reason ? `${v.reason}; ` : ''}SHA-256 matches the digest it was checked against` };
  return { ...v, verdict: 'held', reason: `SHA-256 does not match the digest it was checked against (wanted ${expect.slice(0, 12)}…, got ${sha.slice(0, 12)}…); it stays held` };
}

module.exports = { valid, parse, fromGitHub, judge };
