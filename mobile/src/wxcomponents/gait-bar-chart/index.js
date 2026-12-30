const echarts = require('./engine');
const {chartOptions, tooltip, shiftWindow, windowSize, firstVisible, donutOptions, donutHit, stackOptions, lineOptions, loadBand} = require('./chart-options');
const { encodePng } = require('./png');

function canvasAdapter(node, width, height) {
  return {
    get width() { return node.width; },
    set width(value) { node.width = Math.round(value); },
    get height() { return node.height; },
    set height(value) { node.height = Math.round(value); },
    getContext: (kind) => node.getContext(kind),
    getBoundingClientRect: () => ({ left:0, top:0, width, height }),
    // WeChat touch events arrive through WXML, not DOM listeners.
    addEventListener() {},
    removeEventListener() {},
  };
}

if (typeof wx.createOffscreenCanvas === 'function') {
  echarts.setPlatformAPI({
    createCanvas: () => wx.createOffscreenCanvas({type:'2d',width:1,height:1}),
  });
}

Component({
  properties: {
    points:{type:Array,value:[]}, dark:{type:Boolean,value:false},
    unit:{type:String,value:''}, load:{type:Boolean,value:false},
    clearEpoch:{type:Number,value:0},
    mode:{type:String,value:'bar'}, selectedSlice:{type:String,value:''},
  },
  data: {hasEarlier:false, hasLater:false, frame:''},
  observers: {
    points(points) {
      const dateRange = points[0]?.key + '|' + points[points.length - 1]?.key;
      if (this._dateRange !== dateRange) {
        this._dateRange = dateRange;
        this._from = null;
      }
      if (this._chart && !this._failed) this.draw();
    },
    'dark, unit, load'() { if (this._chart && !this._failed) this.draw(); },
    clearEpoch() { this.clearSelection(false); },
    'mode, selectedSlice'() { if (this._chart && !this._failed) this.draw(); },
  },
  lifetimes: {
    ready() { this._active = true; this.init(0); },
    detached() {
      this._active = false;
      if (this._retry) clearTimeout(this._retry);
      if (this._chart) { this._chart.dispose(); this._chart = null; }
      this._surface = null;
    },
  },
  methods: {
    init(attempt) {
      try {
        if (typeof wx.createOffscreenCanvas !== 'function') { this.unavailable(); return; }
        this.createSelectorQuery().select('#plot').boundingClientRect().exec(res => {
          if (!this._active) return;
          const target = res?.[0];
          if (!target?.width || !target.height || !this.data.points.length) {
            if (attempt < 5) { this._retry = setTimeout(() => this.init(attempt + 1), 70); return; }
            this.unavailable(); return;
          }
          try {
            this._width = target.width;
            this._height = target.height;
            const dpr = Math.min(1.5, Math.sqrt(105000 / (target.width * target.height)));
            this._surface = wx.createOffscreenCanvas({type:'2d',width:1,height:1});
            const canvas = canvasAdapter(this._surface, target.width, target.height);
            this._chart = echarts.init(canvas, null, {renderer:'canvas',width:target.width,height:target.height,devicePixelRatio:dpr});
            this.draw();
          } catch (_) { this.unavailable(); }
        });
      } catch (_) { this.unavailable(); }
    },
    unavailable() {
      if (this._failed) return;
      this._failed = true;
      if (this._chart) { this._chart.dispose(); this._chart = null; }
      this._surface = null;
      this.triggerEvent('unavailable');
    },
    imageReady() {
      if (!this._ready) { this._ready = true; this.triggerEvent('chartready'); }
    },
    draw(selectionOnly = false) {
      const all = this.data.points;
      if (this.data.mode === 'donut') {
        if (!all.some(point => point.amount > 0)) { this.unavailable(); return; }
        this._chart.setOption(donutOptions(all, this.data.dark, this.data.selectedSlice), true);
        this.exportFrame(false, false);
        return;
      }
      if (!all.some(point => Number.isFinite(point.amount))) { this.unavailable(); return; }
      const size = windowSize(this._width);
      const first = this._from ?? firstVisible(all, this._width);
      const visible = all.slice(first, first + size);
      this._visible = visible;
      if (this.data.mode === 'stack') {
        this._chart.setOption(stackOptions(visible, all, this.data.selectedSlice, this.data.dark), true);
        this.exportFrame(first > 0, first + size < all.length);
        return;
      }
      const line = this.data.mode === 'line';
      const animate = !selectionOnly;
      this._chart.setOption(line ? lineOptions(visible, all, this._selected, this.data.dark, this.data.unit) :
        chartOptions({visible, all, selectedKey:this._selected, dark:this.data.dark, load:this.data.load, unit:this.data.unit, animate}), true);
      const graphics = line ? loadBand(visible, this._chart, this.data.dark) : [];
      const index = visible.findIndex(point => point.key === this._selected);
      if (index !== -1) {
        const point = visible[index];
        const x = this._chart.convertToPixel({xAxisIndex:0}, index);
        const y = this._chart.convertToPixel({yAxisIndex:0}, point.amount ?? 0);
        graphics.push(...tooltip(point, x, y, this._width, this.data.dark));
      }
      if (graphics.length) this._chart.setOption({graphic:{elements:graphics}});
      const hasEarlier = first > 0, hasLater = first + size < all.length;
      this.exportFrame(hasEarlier, hasLater);
    },
    exportFrame(hasEarlier, hasLater) {
      try {
        this._chart.getZr().flush();
        const surface = this._surface;
        let frame;
        if (typeof surface.toDataURL === 'function') {
          try { frame = surface.toDataURL('image/png'); } catch (_) { /* Use the pixel path. */ }
        }
        if (typeof frame !== 'string' || !frame.startsWith('data:image/png;base64,')) {
          const pixels = surface.getContext('2d').getImageData(0, 0, surface.width, surface.height);
          const png = encodePng(surface.width, surface.height, pixels.data);
          frame = 'data:image/png;base64,' + wx.arrayBufferToBase64(png.buffer);
        }
        this.setData({frame,hasEarlier,hasLater});
      } catch (_) { this.unavailable(); }
    },
    pick(event, touch) {
      if (!this._chart) return;
      const clientX = touch?.clientX ?? event.detail?.x;
      const clientY = touch?.clientY ?? event.detail?.y;
      if (Number.isFinite(clientX) && Number.isFinite(clientY)) {
        this.createSelectorQuery().select('#plot').boundingClientRect().exec(res => {
          const rect = res?.[0];
          if (rect) this.pickLocal(clientX - rect.left, clientY - rect.top);
        });
      } else this.pickLocal(touch?.x, touch?.y);
    },
    pickLocal(x, y) {
      if (!this._chart) return;
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      if (this.data.mode === 'donut') {
        const key = donutHit(this.data.points, this._width, this._height, x, y);
        if (key == null) this.triggerEvent('chartdismiss');
        else this.triggerEvent('chartselect', {key});
        return;
      }
      const index = this._chart.convertFromPixel({xAxisIndex:0}, x);
      const point = this._visible?.[index];
      const stack = this.data.mode === 'stack';
      const dismiss = () => stack ? this.triggerEvent('chartdismiss') : this.clearSelection();
      if (!point) { dismiss(); return; }
      const center = this._chart.convertToPixel({xAxisIndex:0}, index);
      const baseline = this._chart.convertToPixel({yAxisIndex:0}, 0);
      const top = this._chart.convertToPixel({yAxisIndex:0}, point.amount ?? 0);
      const nearColumn = Math.abs(x - center) <= 14;
      const hitBar = this.data.mode === 'line' ? point.amount != null && Math.abs(y - top) <= 14 :
        point.amount != null && y >= top - 6 && y <= baseline + 4;
      const hitDate = y > baseline + 4 && y <= baseline + 22;
      if (!nearColumn || (!hitBar && !hitDate)) { dismiss(); return; }
      if (stack) { this.triggerEvent('chartselect', {key:point.key}); return; }
      if (this._selected === point.key) return;
      this._selected = point.key;
      this.draw(true);
      this.triggerEvent('chartselect');
    },
    clearSelection(notify = true) {
      if (this._selected == null) return;
      this._selected = null;
      if (this._chart) this.draw(true);
      if (notify) this.triggerEvent('chartdismiss');
    },
    startTouch(event) {
      this._origin = event.touches?.length === 1 ? event.touches[0] : null;
      this._hasMoved = false;
      this._ignoreTapUntil = 0;
    },
    moveTouch(event) {
      if (!this._origin || event.touches?.length !== 1) { this.cancelTouch(); return; }
      const point = event.touches[0];
      if (Math.abs((point.clientX ?? point.x) - (this._origin.clientX ?? this._origin.x)) > 10 ||
          Math.abs((point.clientY ?? point.y) - (this._origin.clientY ?? this._origin.y)) > 10) this._hasMoved = true;
    },
    endTouch(event) {
      const start = this._origin, finish = event.changedTouches?.[0];
      this._origin = null;
      if (!this._chart || !start || !finish || event.touches?.length) return;
      const dx = (finish.clientX ?? finish.x) - (start.clientX ?? start.x);
      const dy = (finish.clientY ?? finish.y) - (start.clientY ?? start.y);
      if (Math.abs(dx) > 36 && Math.abs(dx) > Math.abs(dy) * 1.4) {
        if (this.data.mode === 'donut') { this._ignoreTapUntil = Date.now() + 400; return; }
        const all = this.data.points;
        const first = this._from ?? firstVisible(all, this._width);
        this._from = shiftWindow(first, windowSize(this._width), all.length, dx < 0 ? 1 : -1);
        if (this._from !== first) {
          if (this.data.mode === 'stack' && this.data.selectedSlice) this.triggerEvent('chartdismiss');
          if (this._selected != null) this.clearSelection();
          else this.draw();
        }
      } else if (!this._hasMoved && Math.abs(dx) <= 10 && Math.abs(dy) <= 10) this.pick(event, finish);
      this._ignoreTapUntil = Date.now() + 400;
    },
    cancelTouch() { this._origin = null; this._ignoreTapUntil = Date.now() + 400; },
    tapFallback(event) {
      if (Date.now() >= (this._ignoreTapUntil || 0)) this.pick(event, event.changedTouches?.[0]);
    },
  },
});
