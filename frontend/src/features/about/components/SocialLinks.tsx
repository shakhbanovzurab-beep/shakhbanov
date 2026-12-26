import { SOCIAL_LINKS } from "@/features/about/lib/profile";
import { NetworkIcon } from "@/shared/ui/NetworkIcon";

/**
 * Ссылки на профили владельца.
 *
 * Значок идёт с подписью, а не вместо неё: голая иконка требует от читателя
 * узнать логотип, а от скринридера — надписи, которой на картинке нет.
 * `rel="me"` — тот же сигнал принадлежности профиля, что и `sameAs` в
 * разметке, только для тех, кто читает HTML, а не JSON-LD.
 */
export function SocialLinks() {
  return (
    <ul className="m-0 flex list-none flex-wrap gap-3 p-0">
      {SOCIAL_LINKS.map((link) => (
        <li key={link.key}>
          <a
            href={link.href}
            rel="me noopener noreferrer"
            target="_blank"
            className="lift flex items-center gap-2.5 rounded-full border border-[var(--color-divider)] px-[18px] py-2.5 transition-colors hover:bg-[var(--color-surface)]"
          >
            <span className="flex-none opacity-80">
              <NetworkIcon network={link.key} size={21} />
            </span>
            <span className="text-[15px] font-bold">{link.label}</span>
            <span className="text-[14px] opacity-60">{link.handle}</span>
          </a>
        </li>
      ))}
    </ul>
  );
}
