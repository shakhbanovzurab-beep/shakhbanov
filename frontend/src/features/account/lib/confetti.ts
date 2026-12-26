/**
 * Конфетти для нового читателя: три волны залпов из нижних углов окна.
 *
 * Своё, а не библиотека: нужен ровно один эффект на всё приложение, а
 * готовые пакеты рисуют в Web Worker из blob-адреса — его режет политика
 * содержимого сайта. Модуль подключается только динамическим импортом из
 * `WelcomeConfetti`, поэтому в бандл кабинета не входит.
 *
 * Холст — поверх страницы, без указателя и вне дерева доступности: залп
 * украшает приветствие, а не сообщает его. Само приветствие говорит
 * уведомление.
 */

/** Волны залпа: бумажек на волну и когда она стартует. Три волны вместо одной
 *  дают празднику длиться, а не мелькнуть. */
const PER_WAVE = 160;
const WAVES_MS = [0, 500, 1000];
const LIFETIME_MS = 5000;
const FADE_MS = 900;
const GRAVITY = 1400;
const DRAG = 0.985;
/** Токены палитры сайта: залп в цветах страницы, а не радугой. */
const TOKENS = ["--color-accent", "--color-accent-2", "--color-accent-500", "--color-accent-2-400"];
const FALLBACK = ["#c67139", "#aebf92", "#d67f48", "#728157"];

type Piece = {
  delay: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  angle: number;
  spin: number;
  size: number;
  color: string;
};

function palette(): string[] {
  const style = getComputedStyle(document.documentElement);
  return TOKENS.map((token, index) => style.getPropertyValue(token).trim() || FALLBACK[index]);
}

/** Частица летит из своего угла вверх и к середине, с разбросом. */
function spawn(
  index: number,
  delay: number,
  width: number,
  height: number,
  colors: string[],
): Piece {
  const fromLeft = index % 2 === 0;
  const spread = (Math.random() - 0.5) * 0.7;
  const angle = (fromLeft ? -Math.PI / 3 : (-2 * Math.PI) / 3) + spread;
  const speed = height * (1.1 + Math.random() * 0.9);
  return {
    delay,
    x: fromLeft ? 0 : width,
    y: height,
    vx: Math.cos(angle) * speed,
    vy: Math.sin(angle) * speed,
    angle: Math.random() * Math.PI,
    spin: (Math.random() - 0.5) * 12,
    size: 6 + Math.random() * 6,
    color: colors[index % colors.length],
  };
}

function step(piece: Piece, seconds: number): void {
  piece.vx *= DRAG;
  piece.vy = piece.vy * DRAG + GRAVITY * seconds;
  piece.x += piece.vx * seconds;
  piece.y += piece.vy * seconds;
  piece.angle += piece.spin * seconds;
}

function draw(context: CanvasRenderingContext2D, piece: Piece): void {
  context.save();
  context.translate(piece.x, piece.y);
  context.rotate(piece.angle);
  context.fillStyle = piece.color;
  // Сплюснутый по косинусу прямоугольник выглядит как бумажка, что
  // кувыркается в воздухе, а не как плоский квадрат.
  context.fillRect(-piece.size / 2, -piece.size / 4, piece.size, (piece.size / 2) * Math.cos(piece.angle * 2));
  context.restore();
}

/** Запускает залп; возвращает функцию, которая обрывает его досрочно. */
export function burst(): () => void {
  const canvas = document.createElement("canvas");
  canvas.setAttribute("aria-hidden", "true");
  canvas.style.cssText = "position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:60";
  const context = canvas.getContext("2d");
  if (!context) return () => undefined;

  const width = window.innerWidth;
  const height = window.innerHeight;
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  context.scale(ratio, ratio);
  document.body.append(canvas);

  const colors = palette();
  const pieces = WAVES_MS.flatMap((delay) =>
    Array.from({ length: PER_WAVE }, (_, index) => spawn(index, delay, width, height, colors)),
  );
  const started = performance.now();
  let previous = started;
  let frame = 0;

  const stop = () => {
    cancelAnimationFrame(frame);
    canvas.remove();
  };

  const tick = (now: number) => {
    const elapsed = now - started;
    if (elapsed >= LIFETIME_MS) return stop();
    // Шаг ограничен: после свёрнутой вкладки частицы не телепортируются.
    const seconds = Math.min((now - previous) / 1000, 1 / 30);
    previous = now;
    context.clearRect(0, 0, width, height);
    context.globalAlpha = Math.min(1, (LIFETIME_MS - elapsed) / FADE_MS);
    for (const piece of pieces) {
      // Волна ещё не стартовала — её бумажки ждут в углу невидимыми.
      if (elapsed < piece.delay) continue;
      step(piece, seconds);
      draw(context, piece);
    }
    frame = requestAnimationFrame(tick);
  };

  frame = requestAnimationFrame(tick);
  return stop;
}
