// Prepare a clean copy of the HBuilderX release without pulling in source or caches.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const source = path.join(root, 'unpackage', 'dist', 'build', 'mp-weixin');
const uploadRoot = path.join(root, 'unpackage', 'ready-upload');
const budget = 2_000_000;
const jsTarget = 'es2017';
const dirs = ['adapters', 'common', 'components', 'config', 'domain', 'pages', 'services', 'static', 'utils', 'wxcomponents'];
const rootFiles = ['app.js', 'app.json', 'app.wxss', 'uvue.wxss'];
const extensions = new Set(['.js', '.json', '.wxss', '.wxml', '.wxs', '.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif', '.woff', '.woff2', '.ttf']);

function collect(directory, relative, files) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const label = path.join(relative, entry.name);
    if (entry.name.startsWith('.') || entry.isSymbolicLink() || entry.name === 'node_modules' || entry.name === 'miniprogram_npm') {
      throw new Error('Unexpected filesystem entry in release: ' + label);
    }
    const file = path.join(directory, entry.name);
    if (entry.isDirectory()) collect(file, label, files);
    else if (entry.isFile() && (extensions.has(path.extname(entry.name).toLowerCase()) || /^(echarts|zrender)-(LICENSE|NOTICE)\.txt$/.test(entry.name))) files.push(label);
    else throw new Error('Unexpected release file: ' + label);
  }
}

function main() {
  const appid = (process.env.WECHAT_MINI_APP_ID || '').trim();
  if (!/^wx[0-9a-f]{16}$/i.test(appid)) throw new Error('Set WECHAT_MINI_APP_ID locally to the intended registered AppID.');
  const upstream = JSON.parse(fs.readFileSync(path.join(source, 'project.config.json'), 'utf8'));
  if (upstream.appid && upstream.appid !== 'touristappid' && upstream.appid !== appid) throw new Error('The compiled project is configured for another AppID.');
  const files = [...rootFiles];
  for (const dir of dirs) {
    const current = path.join(source, dir);
    if (fs.existsSync(current)) {
      if (!fs.lstatSync(current).isDirectory()) throw new Error('Unexpected release directory: ' + dir);
      collect(current, dir, files);
    }
  }
  const app = JSON.parse(fs.readFileSync(path.join(source, 'app.json'), 'utf8'));
  if (!Array.isArray(app.pages) || !app.pages.includes('pages/training/index') ||
      !app.usingComponents?.['gait-bar-chart']) throw new Error('Rebuild the current mobile release before packaging.');
  const posixFiles = files.map(file => file.split(path.sep).join('/'));
  if (posixFiles.filter(file => file.endsWith('/engine.js')).length !== 1 ||
      !posixFiles.includes('wxcomponents/gait-bar-chart/png.js')) {
    throw new Error('Missing chart fix or duplicate ECharts engine.');
  }
  const template = fs.readFileSync(path.join(source, 'wxcomponents/gait-bar-chart/index.wxml'), 'utf8');
  if (!template.includes('<image') || template.includes('<canvas')) throw new Error('Outdated chart renderer in release.');
  const subPackages = app.subPackages || app.subpackages || [];
  if (!subPackages.some(pkg => pkg.root.replace(/\/$/, '') === 'pages/workspace')) throw new Error('Workspace subpackage missing from release.');
  const allPages = [...app.pages, ...subPackages.flatMap(pkg => pkg.pages.map(page => pkg.root.replace(/\/$/, '') + '/' + page))];
  for (const page of allPages) {
    if (!posixFiles.includes(page + '.wxml') || !posixFiles.includes(page + '.js')) throw new Error('Missing entry page: ' + page);
  }
  const config = JSON.stringify({
    ...upstream, appid, miniprogramRoot: './', compileType: 'miniprogram',
    packOptions: { ignore: [] },
    setting: {
      ...upstream.setting,
      urlCheck: true,
      // JS is lowered locally before packaging. Avoid a second IDE compatibility pass.
      es6: false, es7: false, minified: true, minifyWXML: true, minifyWXSS: true,
      uploadWithSourceMap: false,
    },
  }, null, 2) + '\n';
  const { transformSync } = require(require.resolve('esbuild', { paths: [path.resolve(root, '../web')] }));
  const payloads = files.map(file => {
    const input = path.join(source, file);
    if (!fs.lstatSync(input).isFile()) throw new Error('Unexpected file type: ' + file);
    const data = fs.readFileSync(input);
    if (path.extname(file) !== '.js') return { file, data };
    const { code, warnings } = transformSync(data.toString('utf8'), {
      sourcefile: file, target: jsTarget, loader: 'js', minifyWhitespace: true, legalComments: 'inline',
    });
    if (warnings.some(item => item.id === 'unsupported-target')) {
      throw new Error('Unsupported JavaScript syntax in ' + file);
    }
    return { file, data: Buffer.from(code) };
  });
  const bytes = payloads.reduce((total, { data }) => total + data.length, Buffer.byteLength(config));
  const packageBytes = Object.fromEntries(subPackages.map(pkg => [pkg.root.replace(/\/$/, ''), 0]));
  let mainBytes = Buffer.byteLength(config);
  for (const { file, data } of payloads) {
    const relative = file.split(path.sep).join('/');
    const packageRoot = Object.keys(packageBytes).find(root => relative.startsWith(root + '/'));
    if (packageRoot) packageBytes[packageRoot] += data.length;
    else mainBytes += data.length;
  }
  for (const [name, size] of Object.entries({ main: mainBytes, ...packageBytes })) {
    if (size >= budget) throw new Error('Package ' + name + ' size ' + size + ' exceeds local budget ' + budget);
  }
  fs.mkdirSync(uploadRoot, { recursive: true });
  const destination = fs.mkdtempSync(path.join(uploadRoot, 'mp-weixin-'));
  for (const { file, data } of payloads) {
    const entry = path.join(destination, file);
    fs.mkdirSync(path.dirname(entry), { recursive: true });
    fs.writeFileSync(entry, data, { flag: 'wx' });
  }
  fs.writeFileSync(path.join(destination, 'project.config.json'), config, { flag: 'wx' });
  console.log(JSON.stringify({ directory: destination, files: files.length + 1, jsTarget, bytes, mainBytes, packageBytes, budget, headroom: budget - mainBytes }));
}

main();
