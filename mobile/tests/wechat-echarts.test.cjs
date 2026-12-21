const { test } = require('node:test');
const assert = require('node:assert/strict');
const { inflateSync } = require('node:zlib');
const { encodePng } = require('../wxcomponents/gait-bar-chart/png');
const { chartOptions, tooltip, windowSize, firstVisible } = require('../wxcomponents/gait-bar-chart/chart-options');

function canvas2D(texts = []) {
  const drawing = new Proxy({
    measureText: (text) => ({ width: String(text).length * 7 }),
    fillText: (text) => { texts.push(text); },
    getImageData: (_x, _y, width, height) => ({ data: new Uint8ClampedArray(width * height * 4) }),
  }, { get: (target, key) => key in target ? target[key] : () => undefined });
  return { width: 0, height: 0, getContext: () => drawing };
}

test('real ECharts renders, switches, and clears a selected date; swiping is not a tap', () => {
  const points = Array.from({length: 28}, (_, index) => ({
    key: 'day-' + index, date:'2026-11-' + String(index + 1).padStart(2, '0'),
    amount: index % 4 ? 9.5 : 0, reading: index % 4 ? '9.5 公里' : '0 公里',
  }));
  const width = 330, height = 184;
  const drawn = [];
  const events = [], selections = [];
  let definition;
  global.wx = {
    getSystemInfoSync() { return {}; },
    createOffscreenCanvas: () => canvas2D(drawn),
    arrayBufferToBase64: data => Buffer.from(data).toString('base64'),
  };
  global.Component = (component) => { definition = component; };
  delete require.cache[require.resolve('../wxcomponents/gait-bar-chart/index')];
  require('../wxcomponents/gait-bar-chart/index');
  const instance = {
    ...definition.methods,
    data:{...definition.data, points, unit:'公里'},
    createSelectorQuery() {
      return {select() { return this; }, boundingClientRect() { return this; }, exec(callback) { callback([{left:12,top:110,width,height}]); }};
    },
    setData(value) { Object.assign(this.data, value); },
    triggerEvent(name, detail) { events.push(name); if (detail?.key) selections.push(detail.key); },
  };
  try {
    definition.lifetimes.ready.call(instance);
    const initialFirst = firstVisible(points, width);
    assert.equal(instance._visible.length, windowSize(width));
    assert.ok(instance.data.hasEarlier);
    assert.match(instance.data.frame, /^data:image\/png;base64,/);
    instance.imageReady();
    const x = instance._chart.convertToPixel({xAxisIndex:0}, 2);
    const y = instance._chart.convertToPixel({yAxisIndex:0}, 3);
    const point = {clientX:x+12,clientY:y+110};
    instance.startTouch({touches:[point]});
    instance.endTouch({touches:[], changedTouches:[point]});
    assert.equal(instance._selected, points[initialFirst + 2].key);
    const series = instance._chart.getOption().series[0].data;
    assert.notEqual(series[0].itemStyle.color, series[2].itemStyle.color);
    instance._chart.getZr().flush();
    assert.ok(drawn.includes(points[initialFirst + 2].date));
    assert.ok(drawn.includes(points[initialFirst + 2].reading));
    const nextX = instance._chart.convertToPixel({xAxisIndex:0}, 3);
    instance.pickLocal(nextX, y);
    assert.equal(instance._selected, points[initialFirst + 3].key);
    assert.deepEqual(events, ['chartready', 'chartselect', 'chartselect']);
    instance.pickLocal(nextX, instance._chart.convertToPixel({yAxisIndex:0}, 9.5) - 9);
    assert.equal(instance._selected, null);
    assert.equal(events.at(-1), 'chartdismiss');
    const unselected = instance._chart.getOption();
    assert.equal(unselected.series[0].data[2].itemStyle.color, unselected.series[0].data[3].itemStyle.color);
    assert.equal(unselected.graphic?.[0]?.elements?.length ?? 0, 0);
    instance.pickLocal(x, y);
    const count = events.length;
    definition.observers.clearEpoch.call(instance);
    assert.equal(instance._selected, null);
    assert.equal(events.length, count);
    instance.pickLocal(x, y);
    instance.startTouch({touches:[point]});
    const target = {clientX:point.clientX+70,clientY:point.clientY};
    instance.moveTouch({touches:[target]});
    instance.endTouch({touches:[], changedTouches:[target]});
    assert.equal(instance._selected, null);
    assert.ok(instance._from < initialFirst);
    assert.equal(events.at(-1), 'chartdismiss');
    assert.equal(events.includes('unavailable'), false);
    instance.data.mode = 'donut';
    instance.data.points = [
      {key:'轻松跑', color:'#1976d2', amount:12},
      {key:'间歇跑', color:'#1f7a68', amount:4},
      {key:'未分类', color:'#8293a4', amount:null},
    ];
    instance.draw();
    assert.equal(instance._chart.getOption().series[0].type, 'pie');
    assert.deepEqual(instance._chart.getOption().series[0].data.map(item => item.value), [12, 4]);
    assert.ok(drawn.includes('16 km'));
    instance.pickLocal(width / 2 + 60, height / 2);
    instance.pickLocal(width / 2 - 45, height / 2 - 45);
    assert.deepEqual(selections, ['轻松跑', '间歇跑']);
    instance.data.selectedSlice = '间歇跑';
    definition.observers['mode, selectedSlice'].call(instance);
    assert.equal(instance._chart.getOption().series[0].data[0].itemStyle.opacity, 0.38);
    assert.ok(drawn.includes('4 km'));
    instance.pickLocal(width / 2, height / 2);
    assert.equal(events.at(-1), 'chartdismiss');
    instance.data.mode = 'stack';
    instance.data.selectedSlice = 'b';
    instance.data.points = [
      {key:'a', label:'第 1 周', amount:12, parts:[{key:'轻松跑', color:'#1976d2', amount:10}, {key:'节奏跑', color:'#e38315', amount:2}]},
      {key:'b', label:'第 2 周', amount:11, parts:[{key:'轻松跑', color:'#1976d2', amount:5}, {key:'节奏跑', color:'#e38315', amount:6}]},
    ];
    definition.observers.points.call(instance, instance.data.points);
    const stacked = instance._chart.getOption();
    assert.deepEqual(stacked.xAxis[0].data, ['第 1 周', '第 2 周']);
    assert.deepEqual(stacked.series.map(series => [series.name, series.stack, ...series.data.map(item => item.value)]),
      [['轻松跑', 'km', 10, 5], ['节奏跑', 'km', 2, 6]]);
    assert.equal(stacked.series[0].data[0].itemStyle.opacity, 0.35);
    instance.pickLocal(instance._chart.convertToPixel({xAxisIndex:0}, 1), instance._chart.convertToPixel({yAxisIndex:0}, 10));
    assert.equal(selections.at(-1), 'b');
    instance.data.mode = 'line';
    instance.data.points = [
      {key:'1', date:'2026-07-01', amount:200, lower:100, upper:300, reading:'200 分'},
      {key:'2', date:'2026-07-02', amount:260, lower:120, upper:320, reading:'260 分'},
      {key:'3', date:'2026-07-03', amount:null, lower:null, upper:null, reading:'负荷暂无'},
      {key:'4', date:'2026-07-04', amount:0, lower:400, upper:200, reading:'0 分'},
    ];
    definition.observers.points.call(instance, instance.data.points);
    const loadLine = instance._chart.getOption();
    assert.equal(loadLine.series[0].type, 'line');
    assert.equal(loadLine.series[0].connectNulls, false);
    assert.deepEqual(loadLine.series[0].data.map(point => point.value), [200, 260, null, 0]);
    const bands = loadLine.graphic[0].elements;
    assert.equal(bands.length, 1);
    assert.equal(bands[0].type, 'polygon');
    assert.equal(bands[0].shape.points.length, 4);
    instance.pickLocal(instance._chart.convertToPixel({xAxisIndex:0}, 1), instance._chart.convertToPixel({yAxisIndex:0}, 260));
    assert.equal(instance._selected, '2');
    assert.equal(instance._chart.getOption().graphic[0].elements.filter(shape => shape.type === 'polygon').length, 1);
    instance.pickLocal(3, 3);
    assert.equal(instance._selected, null);
    assert.equal(instance._chart.getOption().graphic[0].elements.filter(shape => shape.type === 'polygon').length, 1);
  } finally {
    definition.lifetimes.detached.call(instance);
    delete global.wx;
    delete global.Component;
  }
});

test('stored PNG fallback writes valid RGBA scanlines in bounded frames', () => {
  const pixels = Uint8ClampedArray.from([255,0,0,255,0,128,255,0]);
  const result = Buffer.from(encodePng(1, 2, pixels));
  assert.equal(result.readUInt32BE(16), 1);
  assert.equal(result.readUInt32BE(20), 2);
  const idatLength = result.readUInt32BE(33);
  assert.equal(result.toString('ascii', 37, 41), 'IDAT');
  assert.deepEqual([...inflateSync(result.subarray(41,41+idatLength))], [0,255,0,0,255,0,0,128,255,0]);
  assert.throws(() => encodePng(500,500,new Uint8Array()), /Invalid chart frame/);
});

test('chart keeps zero and missing separate, and clamps the small tooltip to the canvas', () => {
  const points = [{key:'a',date:'2026-11-28',amount:0}, {key:'b',date:'2026-11-29',amount:null}];
  const option = chartOptions({visible:points, all:points, selectedKey:'a', dark:true, load:true, unit:'分'});
  assert.deepEqual(option.series[0].data.map(item=>item.value), [0, null]);
  const [panel] = tooltip({...points[0],reading:'0 分'}, 310, 10, 320, true);
  assert.ok(panel.x + panel.children[0].shape.width < 320);
  assert.equal(panel.y, 2);
});
