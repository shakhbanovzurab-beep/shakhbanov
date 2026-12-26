/**
 * Полная загрузка страницы по адресу.
 *
 * Отдельный модуль ради одной строки: `window.location` в тестовом DOM не
 * подменить, а модуль — можно. Так тесты входа проверяют, куда уводит
 * форма, не уводя сам тестовый документ.
 */
export function hardNavigate(href: string): void {
  window.location.assign(href);
}
