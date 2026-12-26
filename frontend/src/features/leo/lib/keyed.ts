/**
 * Устойчивые ключи для списков, у которых нет идентификаторов.
 *
 * Блоки ответа и пункты списков приходят от модели без id, а позиция в
 * массиве ключом быть не может: при повторном ответе React сопоставил бы по
 * ней разные по смыслу узлы и оставил бы на месте чужое состояние — открытый
 * блок кода, положение прокрутки, результат запуска.
 *
 * Ключ строится из самого содержимого; повторы разводятся счётчиком, чтобы
 * два одинаковых пункта не столкнулись.
 */
export function keyed<T>(items: readonly T[], identity: (item: T) => string): { key: string; item: T }[] {
  const seen = new Map<string, number>();

  return items.map((item) => {
    const base = identity(item);
    const repeat = seen.get(base) ?? 0;
    seen.set(base, repeat + 1);
    return { key: repeat === 0 ? base : `${base}#${repeat}`, item };
  });
}
