import { AuthFlow } from "@/features/auth/components/AuthFlow";
import { StandaloneAuthDialog } from "@/features/auth/components/AuthOverlays";
import { closeTarget } from "@/features/auth/lib/close-target";
import { authMetadata, loadAuth, type AuthSearchParams } from "@/features/auth/lib/entry";

export const generateMetadata = authMetadata;
export const dynamic = "force-dynamic";

/**
 * Вход прямой ссылкой: перезагрузка, письмо, переход с сервера
 * (`redirect(loginPath(…))` из кабинета и избранного).
 *
 * Отдельной страницы входа больше нет — это то же окно, что открывается
 * поверх страницы при клиентском переходе (`@modal/(.)auth`), только под ним
 * пустая страница сайта. Адрес `/auth` и `/en/auth` остаётся рабочим: на него
 * ведут письма, серверные переходы и возврат провайдеров входа.
 */
export default async function AuthPage({ searchParams }: { searchParams: AuthSearchParams }) {
  const { locale, next, flow } = await loadAuth(searchParams);
  return (
    <StandaloneAuthDialog locale={locale} closeHref={closeTarget(next, locale)}>
      <AuthFlow {...flow} />
    </StandaloneAuthDialog>
  );
}
