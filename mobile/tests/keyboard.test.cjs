const { test } = require('node:test');
const assert = require('node:assert/strict');
const { createKeyboardState } = require('../.test-build/domain/keyboard-state');

test('keyboard avoidance opens, updates spacer, switches focus without closing, and resets cleanly', () => {
  const scheduled = [];
  const state = { height: 0, focusedId: '', scrollTarget: '', spacerHeight: 0 };
  const ctrl = createKeyboardState(
    state,
    (fn) => { scheduled.push(fn); return scheduled.length; },
    () => {},
  );

  ctrl.onFocus('field-wrap-a', { detail: { height: 280 } });
  assert.equal(state.focusedId, 'field-wrap-a');
  assert.equal(state.scrollTarget, 'field-wrap-a');
  assert.equal(state.height, 280);
  assert.equal(state.spacerHeight, 308);

  // Switch focus from A to B; stale blur callback for A must not clear B.
  ctrl.onBlur();
  ctrl.onFocus('field-wrap-b', { detail: { height: 300 } });
  scheduled.shift()();
  assert.equal(state.focusedId, 'field-wrap-b');
  assert.equal(state.height, 300);

  // Keyboard closes via system height event.
  ctrl.onKeyboardHeightChange({ detail: { height: 0 } });
  assert.equal(state.height, 0);
  assert.equal(state.spacerHeight, 0);

  // Blur clears focusedId and scrollTarget.
  ctrl.onBlur();
  scheduled.shift()();
  assert.equal(state.focusedId, '');
  assert.equal(state.scrollTarget, '');

  // Extreme or malformed heights are clamped/ignored safely.
  ctrl.onKeyboardHeightChange({ detail: { height: 9999 } });
  assert.equal(state.height, 600);
  ctrl.onKeyboardHeightChange({ detail: { height: Number.NaN } });
  assert.equal(state.height, 600);
  ctrl.reset();
  assert.equal(state.height, 0);
  assert.equal(state.spacerHeight, 0);
});
