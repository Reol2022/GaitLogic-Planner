import { reactive } from 'vue';
import { createKeyboardState, type KeyboardController, type KeyboardEventLike, type KeyboardStateData } from '../domain/keyboard-state';

export { createKeyboardState };
export type { KeyboardController, KeyboardEventLike, KeyboardStateData };

export function useKeyboardAvoidance(): KeyboardController {
  const state = reactive<KeyboardStateData>({
    height: 0,
    focusedId: '',
    scrollTarget: '',
    spacerHeight: 0,
  });
  return createKeyboardState(state);
}
