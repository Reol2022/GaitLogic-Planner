const test = require('node:test');
const assert = require('node:assert/strict');
const { garminSyncTime, limitationList } = require('../.test-build/utils/presentation');
const { markdownBlocks } = require('../.test-build/utils/markdown');

test('Garmin naive UTC and explicit offsets represent the same instant', () => {
  const value = garminSyncTime('2026-11-26T22:10:00', 'Asia/Shanghai');
  assert.match(value, /06:10/);
  assert.equal(value, garminSyncTime('2026-11-27T06:10:00+08:00', 'Asia/Shanghai'));
  assert.match(garminSyncTime('2026-11-26T22:10:00Z', 'America/New_York'), /17:10/);
  assert.equal(garminSyncTime('bad-date'), '暂无');
});
test('known limitations are localized and unknown raw codes are not exposed', () => {
  const labels = limitationList(['rpe_incomplete_28d', 'rpe_incomplete_28d', 'load_risk_is_not_recovery_clearance', 'a_new_code', 'another_new_code']);
  assert.equal(labels.length, 3);
  assert.equal(labels[1], '训练负荷风险不代表已充分恢复或适合加练。');
  assert.ok(!labels.join().includes('new_code'));
});
test('coach tables, quotes, and numbered lists remain plain text', () => {
  const blocks = markdownBlocks('> 依据\n\n| 指标 | 值 |\n| --- | ---: |\n| 配速 | **4:10** |\n\n1. 建议');
  assert.deepEqual(blocks.map(b => b.kind), ['quote', 'table', 'list']);
  assert.deepEqual(blocks[1].rows, [['指标','值'],['配速','4:10']]);
});
