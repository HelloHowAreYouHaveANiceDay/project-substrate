#!/usr/bin/env node
// Scrub host paths out of a Revit file (.rte/.rfa) in place, same length. Revit embeds the save path and a temp path
// (both with the user name): as UTF-16LE strings, and as ASCII zip entry names. Every run that starts `<drive>:\` or
// `<drive>:/` has its directory part (up to and including the last separator) overwritten with '_'; the file name stays,
// because Revit finds the zip entry by its `.project.xml` suffix (overwriting it makes the file "not a valid .rte").
//
//   node scripts/scrub-rte.mjs <file> [--check]     (--check: exit 1 if a host path is present, writes nothing)
//
// Run it on a freshly saved .rte before committing; the privacy gate (scripts/privacy.mjs) fails on these paths.
// Only runs of 16+ chars count: shorter drive-letter lookalikes are random bytes in the compressed streams, and rewriting those
// corrupts the file.
import fs from 'node:fs';

const [file, flag] = process.argv.slice(2);
if (!file) { console.error('usage: scrub-rte.mjs <file> [--check]'); process.exit(2); }
const buf = fs.readFileSync(file);
let n = 0;
const isPrint = (c) => c >= 0x20 && c <= 0x7e;
const isSep = (c) => c === 0x5c || c === 0x2f;
const isLetter = (c) => (c >= 0x41 && c <= 0x5a) || (c >= 0x61 && c <= 0x7a);

// scrub the directory part of the run whose chars sit at i, i+step, ... < j
function scrubRun(i, j, step) {
  let last = i;
  for (let k = i; k < j; k += step) if (isSep(buf[k])) last = k;
  for (let k = i; k <= last; k += step) buf[k] = 0x5f;
  n++;
}

// UTF-16LE runs
for (let i = 0; i + 5 < buf.length; i++) {
  if (buf[i + 1] === 0 && isLetter(buf[i]) && buf[i + 2] === 0x3a && buf[i + 3] === 0 && isSep(buf[i + 4]) && buf[i + 5] === 0) {
    let j = i;
    while (j + 1 < buf.length && isPrint(buf[j]) && buf[j + 1] === 0) j += 2;
    if ((j - i) / 2 < 16) continue;
    scrubRun(i, j, 2);
    i = j;
  }
}
// ASCII runs
for (let i = 0; i + 2 < buf.length; i++) {
  if (isLetter(buf[i]) && buf[i + 1] === 0x3a && isSep(buf[i + 2])) {
    let j = i;
    while (j < buf.length && isPrint(buf[j])) j++;
    if (j - i < 16) continue;
    scrubRun(i, j, 1);
    i = j;
  }
}
if (flag === '--check') { console.log(`scrub-rte: ${n} path(s)`); process.exit(n ? 1 : 0); }
fs.writeFileSync(file, buf);
console.log(`scrub-rte: ${file}: scrubbed ${n} path(s)`);
