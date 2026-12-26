/**
 * Исполнение команд агента в браузере.
 *
 * Агент не советует читателю вписать код и нажать «Выполнить» — он вписывает и
 * запускает. Но сказать «сделал» он вправе только получив отсюда квитанцию:
 * команда без подтверждённого исхода не считается выполненной.
 *
 * Квитанция — единственное, что агент узнает о результате внутри хода: снимок
 * страницы приезжает с вопросом, а не после каждой команды. Поэтому в неё
 * укладывается всё, по чему принимается следующее решение: класс ошибки и
 * traceback, форма таблицы, первые строки вывода, непройденные пункты
 * проверки. Без этого агент не смог бы ни отладить свой код, ни понять, что
 * задание не зачтено.
 *
 * Разрушительные команды спрашивают читателя. Живое состояние блока есть
 * только здесь, а граф в этот момент стоит на прерывании и ждёт ответа; отказ
 * приезжает обычной квитанцией с `ok: false`.
 *
 * Маршрут приходит от модели, то есть он недоверенный. Документация Next
 * прямо предупреждает: непроверенный адрес в `router.push` исполняется, и
 * `javascript:` открывает путь к XSS. Схема на бэкенде такое отсекает, но
 * проверка стоит и здесь: между схемой и `push` не должно быть ни одного
 * места, где адрес принимается на веру.
 */

import { focusLabBlock, type LabCommandOutcome, runLabCommand } from "@/features/lab/lib/registry";
import { edits } from "@/features/leo/lib/command-edits";
import { type CommandEnvironment, confirmed, talked } from "@/features/leo/lib/command-dialogue";
import { inspection } from "@/features/leo/lib/command-inspection";
import { blockOf, declined, noBlock, receipt } from "@/features/leo/lib/command-receipts";
import { commandText } from "@/features/leo/lib/command-text";
import type { CommandOutcome, LeoCommand } from "@/features/leo/types";
import { localizedPath } from "@/shared/lib/locale-path";

/** Куда агенту позволено уводить читателя: только внутрь этого сайта. */
function isInternal(route: string): boolean {
  // Один ведущий слеш и никаких пробелов. Двойной слеш — это адрес чужого
  // хоста в протоколо-относительной записи, и он бы увёл с сайта.
  return /^\/(?!\/)[^\s]*$/.test(route);
}

/**
 * Выполняет команду и отчитывается о результате.
 *
 * Переход не ждёт отрисовки новой страницы: `push` возвращается сразу, а
 * дожидаться загрузки значило бы держать ход агента открытым на всё время
 * навигации. Читателю важно, что переход начался.
 */
export async function runLeoCommand(
  command: LeoCommand,
  environment: CommandEnvironment,
): Promise<CommandOutcome> {
  const { locale, navigate, ask } = environment;
  const say = commandText(locale);
  const NO_BLOCK = noBlock(locale);
  const DECLINED = declined(locale);
  const settle = (outcome: LabCommandOutcome, blockId?: string) => receipt(outcome, locale, blockId);

  // Осмотр и разговор разбираются первыми и отдельно: первый ничего не меняет,
  // второй меняет не страницу, а договорённость с человеком. Путать их с
  // командами, которые правят работу читателя, нельзя.
  const inspected = await inspection(command, locale);
  if (inspected !== null) return inspected;

  const answered = await talked(command, environment);
  if (answered !== null) return answered;

  const changed = await edits(command, environment);
  if (changed !== null) return changed;

  switch (command.type) {
    case "navigate": {
      if (!isInternal(command.route)) {
        return { ok: false, note: say.notRoute(command.route) };
      }
      navigate(localizedPath(command.route, locale));
      return { ok: true, note: say.navigated(command.route) };
    }

    case "open_article": {
      const route = `/blog/${command.slug}`;
      if (!isInternal(route))
        return { ok: false, note: say.notSlug(command.slug) };
      navigate(localizedPath(route, locale));
      return { ok: true, note: say.opened(command.slug) };
    }

    case "focus_block":
      return focusLabBlock(command.block_id)
        ? { ok: true, note: say.focused }
        : NO_BLOCK;

    case "stop_execution":
      // Остановка ничего не теряет: недосчитанное просто не досчиталось.
      return settle(
        await runLabCommand({ type: "stop", blockId: command.block_id }),
        command.block_id,
      );

    case "restart_kernel": {
      const block = blockOf(command.block_id);
      if (!block) return NO_BLOCK;

      // Спрашиваем только тогда, когда есть что терять: в нетронутом ядре
      // переменных нет, и разрешение было бы формальностью.
      const live = block.cells?.some((cell) => cell.executed) ?? false;
      if (
        live &&
        !(await confirmed(ask, say.restartAsk(block.title), locale))
      ) {
        return DECLINED;
      }
      return settle(
        await runLabCommand({ type: "restart", blockId: command.block_id }),
        command.block_id,
      );
    }

    case "install_packages": {
      const block = blockOf(command.block_id);
      if (!block) return NO_BLOCK;

      // Установка меняет окружение и стоит трафика — спрашиваем всегда.
      const listed = command.packages.join(", ");
      if (!(await confirmed(ask, say.installAsk(listed), locale)))
        return DECLINED;
      return settle(
        await runLabCommand({
          type: "install",
          blockId: command.block_id,
          packages: command.packages,
        }),
        command.block_id,
      );
    }

    case "run_block":
      return settle(
        await runLabCommand({
          type: "run",
          blockId: command.block_id,
          cellId: command.cell_id ?? undefined,
        }),
        command.block_id,
      );

    case "run_all":
      return settle(
        await runLabCommand({ type: "run_all", blockId: command.block_id }),
        command.block_id,
      );

    case "check_exercise":
      return settle(
        await runLabCommand({ type: "check", blockId: command.block_id }),
        command.block_id,
      );

    case "set_cell_kind":
      return settle(
        await runLabCommand({
          type: "set_kind",
          blockId: command.block_id,
          cellId: command.cell_id,
          kind: command.kind,
        }),
      );

    default:
      // Команда из будущей версии бэкенда. Молча проглотить её нельзя: агент
      // решит, что действие выполнено.
      return { ok: false, note: say.unknownCommand };
  }
}
