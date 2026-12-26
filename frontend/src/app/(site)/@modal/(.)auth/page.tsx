import { AuthFlow } from "@/features/auth/components/AuthFlow";
import { InterceptedAuthDialog } from "@/features/auth/components/AuthOverlays";
import { authMetadata, loadAuth, type AuthSearchParams } from "@/features/auth/lib/entry";

export const generateMetadata = authMetadata;
export const dynamic = "force-dynamic";

/**
 * Вход поверх текущей страницы при клиентском переходе на `/auth`.
 *
 * Перехват маршрута: адрес в строке — `/auth?next=…` (или `/en/auth`), а
 * страница под окном остаётся той, с которой читатель пришёл, со своей
 * прокруткой. Прямая загрузка того же адреса сюда не попадает и рисует
 * `auth/page.tsx`.
 */
export default async function InterceptedAuthPage({
  searchParams,
}: {
  searchParams: AuthSearchParams;
}) {
  const { locale, flow } = await loadAuth(searchParams);
  return (
    <InterceptedAuthDialog locale={locale}>
      <AuthFlow {...flow} />
    </InterceptedAuthDialog>
  );
}
