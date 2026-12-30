// Minimal RGBA PNG encoder for OffscreenCanvas implementations without toDataURL.
// Stored DEFLATE keeps this offline and avoids introducing another package.
const crcTable = Uint32Array.from({length:256}, (_, index) => {
  let crc = index;
  for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  return crc >>> 0;
});

function encodePng(width, height, rgba) {
  if (!Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1 ||
      width * height > 110000 || rgba.length !== width * height * 4) throw Error('Invalid chart frame');
  const stride = width * 4;
  const scan = new Uint8Array((stride + 1) * height);
  for (let row = 0; row < height; row++) {
    scan.set(rgba.subarray(row * stride, (row + 1) * stride), row * (stride + 1) + 1);
  }
  const deflated = new Uint8Array(2 + scan.length + 5 * Math.ceil(scan.length / 65535) + 4);
  deflated.set([0x78, 0x01]);
  let offset = 2, a = 1, b = 0;
  for (let pos = 0; pos < scan.length;) {
    const count = Math.min(65535, scan.length - pos), inverse = 0xffff ^ count;
    const block = scan.subarray(pos, pos + count);
    pos += count;
    deflated.set([Number(pos === scan.length), count & 255, count >>> 8, inverse & 255, inverse >>> 8], offset);
    deflated.set(block, offset + 5);
    offset += count + 5;
    for (const byte of block) { a = (a + byte) % 65521; b = (b + a) % 65521; }
  }
  new DataView(deflated.buffer).setUint32(offset, (b << 16) | a);
  const header = new Uint8Array(13), headerView = new DataView(header.buffer);
  headerView.setUint32(0, width);
  headerView.setUint32(4, height);
  header.set([8, 6, 0, 0, 0], 8);
  const png = new Uint8Array(8 + 3 * 12 + header.length + deflated.length);
  const view = new DataView(png.buffer);
  png.set([137, 80, 78, 71, 13, 10, 26, 10]);
  offset = 8;
  function append(type, bytes) {
    const start = offset + 4;
    view.setUint32(offset, bytes.length);
    for (let i = 0; i < 4; i++) png[start + i] = type.charCodeAt(i);
    png.set(bytes, start + 4);
    let crc = 0xffffffff;
    for (let i = start; i < start + 4 + bytes.length; i++) crc = (crc >>> 8) ^ crcTable[(crc ^ png[i]) & 255];
    view.setUint32(start + 4 + bytes.length, crc ^ 0xffffffff);
    offset += 12 + bytes.length;
  }
  append('IHDR', header);
  append('IDAT', deflated);
  append('IEND', new Uint8Array());
  return png;
}
module.exports = {encodePng};
