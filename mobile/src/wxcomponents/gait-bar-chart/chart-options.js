const palettes = {
  light: {bar:'#6ec5b8', load:'#7aa9d6', active:'#ee6a24', axis:'#635b55', grid:'rgba(31, 36, 44, 0.12)', tooltip:'#1f242c', title:'#ffcfb0', value:'#ffffff'},
  dark: {bar:'#3b9e93', load:'#5279a2', active:'#ff8c4c', axis:'#b2b9c4', grid:'rgba(255, 255, 255, 0.14)', tooltip:'#f4f6f9', title:'#b96231', value:'#101216'},
};
const grid = { left: 42, right: 12, top: 20, bottom: 27 };

function windowSize(width) { return Math.min(12, Math.max(7, Math.floor((width - grid.left - grid.right) / 28))); }
function firstVisible(points, width) { return Math.max(0, points.length - windowSize(width)); }
function shiftWindow(first, count, length, direction) {
  return Math.max(0, Math.min(Math.max(0, length - count), first + direction * Math.max(1, count - 2)));
}
function maxValue(points, ranges = false) {
  const peak = points.reduce((best, point) => Math.max(best,
    Number.isFinite(point.amount) ? point.amount : 0, ranges && validBand(point) ? point.upper : 0), 0);
  const step = peak > 200 ? 100 : peak > 20 ? 10 : 2;
  return Math.max(2, Math.ceil(peak / step) * step);
}
function validBand(point) {
  return Number.isFinite(point.lower) && Number.isFinite(point.upper) && point.lower >= 0 && point.upper > point.lower;
}
function lineOptions(visible, all, selectedKey, dark, unit) {
  const option = chartOptions({visible, all, dark, unit});
  const ink = dark ? '#8bbcf7' : '#235db1';
  option.yAxis.max = maxValue(all, true);
  option.series = [{
    type:'line', z:4, silent:true, symbol:'circle', showSymbol:true, connectNulls:false,
    lineStyle:{color:ink, width:2.5},
    data:visible.map(point => ({
      value:point.amount, symbolSize:point.key === selectedKey ? 10 : 5,
      itemStyle:{color:ink, borderColor:dark ? '#17232d' : '#ffffff', borderWidth:point.key === selectedKey ? 2 : 0},
    })),
  }];
  return option;
}
function loadBand(points, chart, dark) {
  const pieces = [], run = [];
  function flush() {
    const color = dark ? 'rgba(62, 181, 115, 0.34)' : 'rgba(80, 197, 125, 0.29)';
    if (run.length === 1) {
      const [top, bottom] = run[0];
      pieces.push({ type:'rect', z:1, silent:true, shape:{x:top[0]-3,y:top[1],width:6,height:bottom[1]-top[1]}, style:{fill:color} });
    } else if (run.length > 1) {
      const polygon = run.map(entry => entry[0]).concat(run.slice().reverse().map(entry => entry[1]));
      pieces.push({ type:'polygon', z:1, silent:true, shape:{points:polygon}, style:{fill:color} });
    }
    run.length = 0;
  }
  points.forEach((point, index) => {
    if (!validBand(point)) { flush(); return; }
    const top = chart.convertToPixel({gridIndex:0}, [index, point.upper]);
    const bottom = chart.convertToPixel({gridIndex:0}, [index, point.lower]);
    if (top.every(Number.isFinite) && bottom.every(Number.isFinite)) run.push([top, bottom]);
    else flush();
  });
  flush();
  return pieces;
}
function chartOptions({visible, all, selectedKey, dark, load, unit, animate = true}) {
  const theme = dark ? palettes.dark : palettes.light;
  return {
    animation: animate,
    animationDuration: animate ? 280 : 0,
    animationDurationUpdate: animate ? 220 : 0,
    animationEasing: 'cubicOut',
    grid,
    xAxis: {type: 'category', data: visible.map(point => point.date.slice(5).replace('-', '/')),
      axisLine:{lineStyle:{color:theme.grid}}, axisTick:{show:false},
      axisLabel:{interval:0, fontSize:10, color:theme.axis, hideOverlap:true}},
    yAxis: {type: 'value', min: 0, max:maxValue(all), splitNumber:3, name:unit,
      nameGap:6, nameLocation:'end', nameTextStyle:{color:theme.axis, fontSize:10, align:'right', padding:[0,4,0,0]},
      axisLabel:{color:theme.axis,fontSize:10}, splitLine:{lineStyle:{color:theme.grid, type:'dashed'}}},
    series: [{type: 'bar', silent:true, barMaxWidth:20, data:visible.map(point => ({
      value: Number.isFinite(point.amount) ? point.amount : null,
      itemStyle:{color:point.key === selectedKey ? theme.active : load ? theme.load : theme.bar, borderRadius:[4,4,0,0]},
    }))}],
    graphic: {elements:[]},
  };
}
function tooltip(point, x, y, width, dark) {
  if (!point || !Number.isFinite(x) || !Number.isFinite(y)) return [];
  const palette = dark ? palettes.dark : palettes.light;
  const boxWidth = 105, boxHeight = 45;
  const left = Math.max(4, Math.min(width - boxWidth - 4, x - boxWidth / 2));
  const top = Math.max(2, y - boxHeight - 7);
  return [{
    id:'selection-tooltip', type:'group', silent:true, x:left, y:top, z:10,
    children: [
      { type:'rect', shape:{x:0,y:0,width:boxWidth,height:boxHeight,r:7}, style:{fill:palette.tooltip} },
      { type:'text', style:{x:9,y:7,text:point.date,fill:palette.title,fontSize:10,textVerticalAlign:'top'} },
      { type:'text', style:{x:9,y:22,text:point.reading,fill:palette.value,fontSize:13,fontWeight:700,textVerticalAlign:'top'} },
    ],
  }];
}
const donut = { center: ['50%', '50%'], radius: ['49%', '84%'], startAngle:90 };
function donutOptions(points, dark, selectedKey) {
  const palette = dark ? palettes.dark : palettes.light;
  const selected = points.find(point => point.key === selectedKey);
  const total = points.reduce((sum, point) => sum + (point.amount ?? 0), 0);
  const centerLabel = selected ? selected.key : '已知跑量';
  const amount = selected ? selected.amount : total;
  const centerValue = amount == null ? '距离缺失' : Number(amount.toFixed(2)) + ' km';
  return {
    animation:false,
    series:[{...donut, type:'pie', clockwise:true, silent:true, stillShowZeroSum:false,
      label:{show:false}, labelLine:{show:false}, data:points.filter(point => point.amount > 0).map(point => ({
        name:point.key, value:point.amount, itemStyle:{
          color:point.color, opacity:selected && selected !== point ? 0.38 : 1,
          borderColor:dark ? '#19232d' : '#ffffff', borderWidth:2,
        },
      }))}],
    graphic:{elements:[{type:'group', silent:true, left:'center', top:'middle', children:[
      {type:'text', style:{text:centerLabel, x:0, y:0, fill:palette.axis, fontSize:11, align:'center'}},
      {type:'text', style:{text:centerValue, x:0, y:18, fill:dark ? '#e5f7f4' : '#142933', fontSize:17, fontWeight:700, align:'center'}},
    ]}]},
  };
}
function donutHit(points, width, height, x, y) {
  const dx = x - width / 2, dy = y - height / 2;
  const radius = Math.hypot(dx, dy), half = Math.min(width, height) / 2;
  if (radius < half * 0.49 || radius > half * 0.84) return null;
  const total = points.reduce((sum, point) => sum + (point.amount ?? 0), 0);
  const fraction = ((Math.atan2(dy, dx) + Math.PI / 2 + Math.PI * 2) % (Math.PI * 2)) / (Math.PI * 2);
  const target = fraction * total;
  let end = 0;
  for (const point of points) {
    if (!(point.amount > 0)) continue;
    end += point.amount;
    if (target < end) return point.key;
  }
  return null;
}
function stackOptions(visible, all, selectedKey, dark) {
  const option = chartOptions({visible:[], all, selectedKey:null, dark, unit:'公里'});
  option.xAxis.data = visible.map(point => point.label);
  option.xAxis.axisLabel.width = Math.max(25, 240 / visible.length);
  option.xAxis.axisLabel.overflow = 'truncate';
  option.series = (all[0]?.parts ?? []).map((part, index) => ({
    type:'bar', name:part.key, stack:'km', barMaxWidth:26, silent:true,
    data:visible.map(bucket => ({
      value:bucket.parts[index]?.amount ?? 0,
      itemStyle:{color:part.color, opacity:selectedKey && bucket.key !== selectedKey ? 0.35 : 1},
    })),
  }));
  return option;
}
module.exports = {chartOptions, tooltip, shiftWindow, windowSize, firstVisible, donutOptions, donutHit, stackOptions, lineOptions, loadBand};
