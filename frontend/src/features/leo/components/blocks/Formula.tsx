"use client";

import { useEffect, useState } from "react";

/**
 * Формула в TeX.
 *
 * Единственное место, где вызывается KaTeX: и выносной блок, и запись внутри
 * предложения, и формула из вопроса читателя проходят здесь. `strict: false`
 * оставлен намеренно — читатель вставляет TeX как есть, вперемешку с
 * кириллицей, и придираться к записи вместо того, чтобы её показать, незачем.
 * При неразобранном TeX видна исходная строка, а не пустое место.
 *
 * Библиотека грузится по требованию. Раньше она импортировалась статически, а
 * компонент лежит в дереве панели Leo, которая примонтирована в макете сайта —
 * то есть 82 килобайта сжатого KaTeX доезжали до браузера на **каждой**
 * странице. Формулы в статьях при этом собирает сервер: клиентский KaTeX
 * нужен только ответам агента, а их читатель видит, лишь открыв панель и
 * задав вопрос.
 *
 * Выносная формула заворачивается в прокручиваемую рамку: длинное выражение
 * шире пузыря сообщения, и без неё оно уезжало бы за край панели.
 */

/** Тип нужной части KaTeX: подключать типы целиком ради одной функции незачем. */
type Renderer = {
  renderToString: (
    latex: string,
    options: { displayMode: boolean; throwOnError: boolean; strict: boolean },
  ) => string;
};

// Обещание модуля на всё приложение: десять формул в одном ответе не должны
// приводить к десяти загрузкам.
let pending: Promise<Renderer> | null = null;

function loadKatex(): Promise<Renderer> {
  pending ??= import("katex").then((module) => module.default as unknown as Renderer);
  return pending;
}

export function Formula({ latex, display = false }: { latex: string; display?: boolean }) {
  const [html, setHtml] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    void loadKatex()
      .then((katex) =>
        katex.renderToString(latex, {
          displayMode: display,
          throwOnError: false,
          strict: false,
        }),
      )
      .then((rendered) => {
        if (alive) setHtml(rendered);
      })
      .catch(() => {
        // Не удалось ни загрузить библиотеку, ни разобрать запись: читатель
        // видит исходный TeX. Это лучше пустого места и лучше пропавшей мысли.
      });
    return () => {
      alive = false;
    };
  }, [latex, display]);

  if (html === null) {
    // До загрузки и при неудаче — исходная строка моноширинным. Она читается,
    // копируется и не сдвигает вёрстку при подмене на разметку KaTeX.
    return <code className="font-mono text-[0.92em]">{latex}</code>;
  }

  return (
    <span
      className={display ? "leo-math" : undefined}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
