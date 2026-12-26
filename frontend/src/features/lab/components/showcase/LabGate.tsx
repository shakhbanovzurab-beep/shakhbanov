/**
 * Форма пароля витрины.
 *
 * Серверная и без состояния: отправка уходит обычным POST на `/lab/unlock`,
 * ошибка возвращается параметром адреса. Скрипт форме не нужен вовсе.
 */

const FIELD =
  "w-full rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-4 py-[13px] text-[15px] outline-none focus-visible:border-[var(--color-accent)]";

export function LabGate({ failed }: { failed: boolean }) {
  return (
    <main className="mx-auto max-w-[420px] px-5 pt-24 pb-[120px]">
      <h1 className="m-0 mb-2 font-[family-name:var(--font-heading)] text-[28px]">Лаборатория</h1>
      <p className="mt-0 mb-6 text-[15px] leading-[1.6] opacity-70">
        Витрина инструментов с их кодовыми именами. Вход по паролю.
      </p>
      <form method="post" action="/lab/unlock">
        <label className="mb-3 block">
          <span className="mb-1.5 block text-[13px] opacity-74">Пароль</span>
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            required
            aria-invalid={failed}
            aria-describedby={failed ? "lab-gate-error" : undefined}
            className={FIELD}
          />
        </label>
        <p id="lab-gate-error" role="alert" className="mt-0 mb-3 min-h-[1.5em] text-[13.5px] text-[var(--color-danger)]">
          {failed ? "Пароль не подошёл." : null}
        </p>
        <button
          type="submit"
          className="rounded-full bg-[var(--color-accent)] px-6 py-3 text-[15px] font-semibold text-[var(--color-on-accent)]"
        >
          Войти
        </button>
      </form>
    </main>
  );
}
