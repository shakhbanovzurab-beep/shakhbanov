import { CODE_FOLD_KEY } from "@/features/posts/lib/code-fold";

/**
 * Возвращает блокам кода свёрнутое состояние до первой отрисовки.
 *
 * Скрипт синхронный и стоит сразу за телом статьи: к этому моменту блоки уже
 * в разметке, а браузер ещё не рисовал кадр. Дожидаться гидратации нельзя —
 * читатель увидел бы, как свёрнутый им код разворачивается при перезагрузке.
 *
 * Разметка статьи вставлена через dangerouslySetInnerHTML, поэтому React не
 * сверяет эти узлы и правка атрибутов ему не мешает.
 */
const RESTORE_SCRIPT = `
(function () {
  try {
    var raw = localStorage.getItem('${CODE_FOLD_KEY}');
    if (!raw) return;
    var saved = (JSON.parse(raw) || {})[location.pathname];
    if (!saved || !saved.length) return;
    var figures = document.querySelectorAll('.codeblk-fig');
    for (var i = 0; i < saved.length; i++) {
      var figure = figures[saved[i]];
      if (!figure) continue;
      figure.setAttribute('data-collapsed', 'true');
      var button = figure.querySelector('.codeblk-fold');
      if (!button) continue;
      var label = button.getAttribute('data-unfold-label') || '';
      button.setAttribute('aria-expanded', 'false');
      button.setAttribute('aria-label', label);
      button.setAttribute('title', label);
    }
  } catch (e) {}
})();
`;

export function CodeFoldScript({ nonce }: { nonce?: string }) {
  return <script nonce={nonce} dangerouslySetInnerHTML={{ __html: RESTORE_SCRIPT }} />;
}
