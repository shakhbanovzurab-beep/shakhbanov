import { useSyncExternalStore } from "react";

/**
 * Вид кнопок входа через сервисы.
 *
 * `wide` — кнопка во всю ширину с подписью, `icon` — квадратный знак сервиса.
 * На телефоне две широкие кнопки под формой почты уводят окно входа за
 * экран, поэтому там они встают рядом квадратами: слева Яндекс, справа VK.
 * Оба провайдера разрешают такой вид прямо — Яндекс `buttonView: "icon"`,
 * VK ID — кнопку One Tap шириной в свою высоту.
 */
export type ButtonVariant = "wide" | "icon";

/** Граница телефона — та же, что у `sm:` в Tailwind. */
const NARROW = "(max-width: 639px)";

function subscribe(onChange: () => void): () => void {
  const query = window.matchMedia(NARROW);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

const variantNow = (): ButtonVariant => (window.matchMedia(NARROW).matches ? "icon" : "wide");
// На сервере и при гидратации ширины ещё нет. Кнопки в этот момент не
// ставятся вовсе: широкая, тут же пересозданная квадратной, дважды
// загрузила бы SDK, а у VK ID дважды начала бы поход — и cookie с `state`
// могла бы достаться не той кнопке, что осталась на экране.
const variantOnServer = (): ButtonVariant | null => null;

/** Вид кнопок для текущей ширины окна или `null`, пока она неизвестна. */
export function useButtonVariant(): ButtonVariant | null {
  return useSyncExternalStore<ButtonVariant | null>(subscribe, variantNow, variantOnServer);
}

/** Размер места под кнопку: квадрат 44×44 или строка во всю ширину. */
export function slotClass(variant: ButtonVariant): string {
  return variant === "icon" ? "size-11 shrink-0" : "min-h-11 w-full";
}
