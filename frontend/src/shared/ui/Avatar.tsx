import Image from "next/image";

import { initials } from "@/shared/lib/initials";

type AvatarProps = {
  name: string;
  src?: string | null;
  size: number;
  /** Классы фона и цвета для варианта с инициалами. */
  tone?: string;
  className?: string;
};

/**
 * Аватар человека.
 *
 * Есть картинка — показываем её, нет — инициалы имени на цветной подложке.
 * Никаких «ЗШ» по умолчанию: заглушка чужими инициалами хуже, чем честные
 * буквы того, кто вошёл.
 */
export function Avatar({
  name,
  src,
  size,
  tone = "bg-[var(--color-surface)] text-[var(--color-text)]",
  className = "",
}: AvatarProps) {
  const base = `grid flex-none place-items-center overflow-hidden rounded-full ${className}`;

  if (src) {
    return (
      <span className={base} style={{ width: size, height: size }}>
        <Image
          src={src}
          alt=""
          width={size}
          height={size}
          className="size-full object-cover"
        />
      </span>
    );
  }

  return (
    <span
      aria-hidden
      className={`${base} ${tone} font-bold`}
      style={{ width: size, height: size, fontSize: Math.round(size * 0.36) }}
    >
      {initials(name)}
    </span>
  );
}
