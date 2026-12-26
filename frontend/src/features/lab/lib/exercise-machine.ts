/**
 * Состояние учебного задания.
 *
 * Переходы собраны в одном редьюсере, а не разложены по нескольким
 * `useState`: фаза, результат запуска и вердикт проверки меняются вместе.
 * Правка кода после верного решения обязана снять «решено», запуск — стереть
 * прошлый вердикт, отмена — вернуть в «код написан», а не в «ошибку». По
 * отдельным флагам эти правила разъезжаются на первом же новом сценарии.
 */

import type { CheckVerdict, ExecutionResult, ExercisePhase } from "../types";

export type ExerciseState = {
  phase: ExercisePhase;
  code: string;
  /** Код, с которого задание начинается: по нему работает «Начать заново». */
  readonly starterCode: string;
  result: ExecutionResult | null;
  verdict: CheckVerdict | null;
  /** Сколько подсказок читатель уже открыл. Открываются по одной. */
  revealedHints: number;
  isRunning: boolean;
  isChecking: boolean;
};

export type ExerciseAction =
  | { type: "edited"; code: string }
  | { type: "run_started" }
  | { type: "run_finished"; result: ExecutionResult }
  | { type: "check_started" }
  | { type: "check_finished"; verdict: CheckVerdict }
  | { type: "hint_revealed" }
  | { type: "reset" }
  | { type: "completed" };

export function initialState(starterCode: string): ExerciseState {
  return {
    phase: "not_started",
    code: starterCode,
    starterCode,
    result: null,
    verdict: null,
    revealedHints: 0,
    isRunning: false,
    isChecking: false,
  };
}

/** Фаза по итогу проверки: вердикт и фаза называются по-разному не зря. */
function phaseOf(verdict: CheckVerdict): ExercisePhase {
  if (verdict.verdict === "correct") return "correct";
  return verdict.verdict === "partial" ? "partial" : "incorrect";
}

export function reduce(state: ExerciseState, action: ExerciseAction): ExerciseState {
  switch (action.type) {
    case "edited": {
      if (action.code === state.code) return state;
      // Правка после проверки снимает вердикт: он относился к прошлому коду,
      // и оставлять зелёную галочку над изменённым решением нельзя.
      const phase: ExercisePhase =
        state.phase === "completed" ? "completed" : action.code.trim() === "" ? "not_started" : "editing";
      return { ...state, code: action.code, verdict: null, phase };
    }

    case "run_started":
      return { ...state, isRunning: true, phase: "running", verdict: null };

    case "run_finished": {
      const { result } = action;
      // Остановка — не ошибка и не выполнение: задание возвращается в
      // «код написан», но сам результат сохраняется, чтобы строка состояния
      // сказала «Остановлено», а не притворилась, что запуска не было.
      const phase: ExercisePhase =
        result.status === "success"
          ? "executed"
          : result.status === "cancelled"
            ? "editing"
            : "failed";
      return { ...state, isRunning: false, phase, result };
    }

    case "check_started":
      return { ...state, isChecking: true, phase: "running" };

    case "check_finished":
      return {
        ...state,
        isChecking: false,
        verdict: action.verdict,
        phase: phaseOf(action.verdict),
      };

    case "hint_revealed":
      // Фаза «запросил подсказку» не затирает решённое: подсказку открывают и
      // после верного ответа, чтобы сверить ход мысли.
      return {
        ...state,
        revealedHints: state.revealedHints + 1,
        phase: state.phase === "correct" || state.phase === "completed" ? state.phase : "hinted",
      };

    case "reset":
      return initialState(state.starterCode);

    case "completed":
      return { ...state, phase: "completed" };

    default:
      return state;
  }
}

/** Можно ли отправлять решение на проверку. */
export function canCheck(state: ExerciseState): boolean {
  return !state.isRunning && !state.isChecking && state.code.trim() !== "";
}
