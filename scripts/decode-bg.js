// Decode binary assets from base64 text at build time.
// Binaries are stored as *.b64 because the push tooling only handles UTF-8 text:
//   source/img/bg.jpg.b64                          -> source/img/bg.jpg
//   source/files/spider-tools-extension-*.zip.b64  -> source/files/*.zip
const fs = require('fs');
const path = require('path');

function decodeB64(src) {
  const dest = src.replace(/\.b64$/, '');
  const b64 = fs.readFileSync(src, 'utf8').replace(/\s+/g, '');
  const buf = Buffer.from(b64, 'base64');
  if (!fs.existsSync(dest) || !fs.readFileSync(dest).equals(buf)) {
    fs.writeFileSync(dest, buf);
  }
}

function walk(dir) {
  if (!fs.existsSync(dir)) return;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(p);
    else if (entry.name.endsWith('.b64')) {
      try {
        decodeB64(p);
      } catch (e) {
        hexo.log.warn('decode-b64: ' + p + ': ' + e.message);
      }
    }
  }
}

walk(hexo.source_dir);
