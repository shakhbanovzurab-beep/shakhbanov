/**
 * Знак сервиса на кнопке входа.
 *
 * Нужен запасной кнопке с переходом — когда фирменная кнопка провайдера не
 * загрузилась. Знак встроен в разметку, а не загружается: запасная кнопка
 * как раз для случая, когда сторонние ресурсы недоступны. Подпись остаётся
 * текстом, поэтому знак скрыт от чтения с экрана.
 */

const MARK_CLASS = "size-[18px] shrink-0";

const YANDEX = (
  <svg aria-hidden viewBox="0 0 18 18" className={MARK_CLASS}>
    <circle cx="9" cy="9" r="9" fill="#FC3F1D" />
    <text x="9" y="13" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="#fff">
      Я
    </text>
  </svg>
);

// Знак VK — путь из официального примера кнопки VK ID
// (https://id.vk.com/about/business/go/docs/ru/vkid/latest/vk-id/connection/elements/custom-button/custom-button-web);
// цвет #0077FF менять запрещают требования к дизайну кнопки.
const VK = (
  <svg aria-hidden viewBox="0 0 28 28" className={MARK_CLASS}>
    <rect width="28" height="28" rx="7" fill="#0077FF" />
    <path
      fill="#fff"
      fillRule="evenodd"
      clipRule="evenodd"
      d="M6.8 10.15C6.92 15.87 9.93 19.31 14.89 19.31H15.18V16.05C16.99 16.23 18.34 17.57 18.89 19.31H21.49C20.79 16.7 18.95 15.26 17.81 14.71C18.95 14.03 20.56 12.39 20.94 10.15H18.57C18.07 11.97 16.59 13.62 15.18 13.78V10.15H12.77V16.5C11.3 16.13 9.39 14.35 9.31 10.15H6.8Z"
    />
  </svg>
);

const MARKS: Record<string, React.ReactElement> = { yandex: YANDEX, vk: VK };

export function ProviderMark({ provider }: { provider: string }) {
  return MARKS[provider] ?? null;
}

// Квадрат-иконка 44×44 — для запасной кнопки на телефоне. Повторяет то, что
// рисуют сами провайдеры, чтобы смена фирменной кнопки на запасную не
// бросалась в глаза: VK — знак из шаблона One Tap (`@vkid/sdk`) на #0077FF,
// Яндекс — белая «Я» на #FC3F1D, как у кнопки-иконки конструктора.
const TILE_CLASS = "size-11";

const YANDEX_TILE = (
  <svg aria-hidden viewBox="0 0 44 44" className={TILE_CLASS}>
    <rect width="44" height="44" rx="12" fill="#FC3F1D" />
    <text x="22" y="31" textAnchor="middle" fontSize="26" fontWeight="700" fill="#fff">
      Я
    </text>
  </svg>
);

const VK_TILE = (
  <svg aria-hidden viewBox="0 0 44 44" className={TILE_CLASS}>
    <rect width="44" height="44" rx="12" fill="#0077FF" />
    <g transform="translate(10 10)">
      <path fill="#fff" fillRule="evenodd" clipRule="evenodd" d="M4.27 4.27C3 5.53 3 7.57 3 11.64V12.36C3 16.43 3 18.47 4.27 19.73C5.53 21 7.57 21 11.64 21H12.36C16.43 21 18.47 21 19.73 19.73C21 18.47 21 16.43 21 12.36V11.64C21 7.57 21 5.53 19.73 4.27C18.47 3 16.43 3 12.36 3H11.64C7.57 3 5.53 3 4.27 4.27Z" />
      <path fill="#0077FF" d="M12.61 16C8.56 16 6.1 13.18 6 8.5H8.05C8.12 11.94 9.68 13.4 10.88 13.7V8.5H12.84V11.47C14 11.34 15.21 9.99 15.61 8.5H17.55C17.24 10.33 15.92 11.68 14.99 12.24C15.93 12.69 17.42 13.87 18 16H15.87C15.42 14.57 14.32 13.47 12.84 13.32V16H12.61Z" />
    </g>
  </svg>
);

const TILES: Record<string, React.ReactElement> = { yandex: YANDEX_TILE, vk: VK_TILE };

/** Знак на всю кнопку-иконку; у провайдера без своего квадрата — null. */
export function providerTile(provider: string): React.ReactElement | null {
  return TILES[provider] ?? null;
}
