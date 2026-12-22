// Decode the starry-sky background image from base64 text at build time.
// The image is stored as bg.jpg.b64 because the push tooling only handles UTF-8 text.
const fs = require('fs');
const path = require('path');

const src = path.join(hexo.source_dir, 'img', 'bg.jpg.b64');
const dest = path.join(hexo.source_dir, 'img', 'bg.jpg');

try {
  const b64 = fs.readFileSync(src, 'utf8').trim();
  const buf = Buffer.from(b64, 'base64');
  if (!fs.existsSync(dest) || !fs.readFileSync(dest).equals(buf)) {
    fs.writeFileSync(dest, buf);
  }
} catch (e) {
  hexo.log.warn('decode-bg: ' + e.message);
}
