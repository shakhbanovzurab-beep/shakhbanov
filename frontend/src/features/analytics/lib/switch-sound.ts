/**
 * Щелчок клавишного выключателя для тумблера темы.
 *
 * Звук синтезируем в Web Audio, а не грузим файл: щелчок — это короткий
 * шумовой транзиент с резонансом, собрать его на месте дешевле, чем тянуть
 * ещё один запрос и килобайты в бандл.
 */

type AudioContextCtor = new () => AudioContext;

let context: AudioContext | null = null;
let noise: AudioBuffer | null = null;

/** Контекст создаём только при первом щелчке — до клика он не нужен. */
function getContext(): AudioContext | null {
  if (context) return context;
  const Ctor: AudioContextCtor | undefined =
    window.AudioContext ??
    (window as { webkitAudioContext?: AudioContextCtor }).webkitAudioContext;
  if (!Ctor) return null;
  context = new Ctor();
  return context;
}

/** Кусок белого шума — основа обоих транзиентов, считаем его один раз. */
function getNoise(ctx: AudioContext): AudioBuffer {
  if (noise) return noise;
  const buffer = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * 0.1), ctx.sampleRate);
  const channel = buffer.getChannelData(0);
  for (let i = 0; i < channel.length; i += 1) channel[i] = Math.random() * 2 - 1;
  noise = buffer;
  return buffer;
}

type ClickShape = { gain: number; frequency: number; decay: number };

/** Один транзиент: шум через полосовой фильтр с быстрым затуханием. */
function click(ctx: AudioContext, at: number, { gain, frequency, decay }: ClickShape): void {
  const source = ctx.createBufferSource();
  source.buffer = getNoise(ctx);

  const band = ctx.createBiquadFilter();
  band.type = "bandpass";
  band.frequency.value = frequency;
  band.Q.value = 1.2;

  const envelope = ctx.createGain();
  envelope.gain.setValueAtTime(gain, at);
  // Экспонента не доходит до нуля — целимся в неслышимое значение.
  envelope.gain.exponentialRampToValueAtTime(0.0001, at + decay);

  source.connect(band).connect(envelope).connect(ctx.destination);
  source.start(at);
  source.stop(at + decay);
}

/**
 * Проигрывает «клац»: резкий удар клавиши и тихий отскок пружины через 45 мс.
 *
 * Вызывать только из обработчика клика: до жеста пользователя браузер
 * держит аудиоконтекст в suspended и звука не будет.
 */
export function playSwitchClick(): void {
  try {
    const ctx = getContext();
    if (!ctx) return;
    if (ctx.state === "suspended") void ctx.resume();

    const now = ctx.currentTime;
    click(ctx, now, { gain: 0.3, frequency: 2400, decay: 0.035 });
    click(ctx, now + 0.045, { gain: 0.11, frequency: 1300, decay: 0.05 });
  } catch {
    // Звук — украшение: если Web Audio недоступен, тема переключается молча.
  }
}
