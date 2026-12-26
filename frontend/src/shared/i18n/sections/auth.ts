/** Словарь интерфейса, раздел: вход и регистрация по коду из письма. */

export const ru = {
  logout: "Выйти",
  login: "Вход",
  authFailed: "Не удалось выполнить вход",
  authTitle: "Войдите или создайте аккаунт",
  authLead: "Пришлём код на почту — пароль не нужен.",
  authContinue: "Продолжить с почтой",
  // Ссылка встаёт в шаблон на место {consent}: падеж держит сама строка.
  authConsent: "Согласен на {consent} персональных данных",
  authConsentLink: "обработку",
  authLegal:
    "Продолжая, вы принимаете {offer} и подтверждаете, что ознакомились с {privacy}.",
  authOfferLink: "условия оферты",
  authPrivacyLink: "политикой конфиденциальности",
  authOr: "или",
  authWelcome: "Аккаунт создан — добро пожаловать!",
  // --- Проверка «я не робот» ---
  captchaLoading: "Загружается проверка «я не робот»…",
  captchaFailed: "Проверка «я не робот» не загрузилась.",
  captchaRetry: "Повторить",
  // --- Код из письма ---
  codeTitle: "Проверьте почту",
  codeSentTo: "Отправили шестизначный код на",
  codeLabel: "Код из письма",
  codeFailed: "Код неверен или устарел",
  codeResend: "Отправить код ещё раз",
  codeResendIn: "Новый код можно запросить через {seconds} с",
  codeResent: "Новый код отправлен",
  codeOtherEmail: "Другой адрес",
  emailLabel: "Почта",
  // --- Кабинет: общее ---
  loggedOut: "Вы вышли из аккаунта",
} as const;

export const en: Record<keyof typeof ru, string> = {
  logout: "Log out",
  login: "Log in",
  authFailed: "Could not sign in",
  authTitle: "Sign in or create an account",
  authLead: "We’ll email you a code — no password needed.",
  authContinue: "Continue with email",
  authConsent: "I agree to the {consent} of my personal data",
  authConsentLink: "processing",
  authLegal: "By continuing, you accept the {offer} and acknowledge the {privacy}.",
  authOfferLink: "terms",
  authPrivacyLink: "Privacy Policy",
  authOr: "or",
  authWelcome: "Your account is ready — welcome!",
  captchaLoading: "Loading the human check…",
  captchaFailed: "The human check failed to load.",
  captchaRetry: "Try again",
  codeTitle: "Check your email",
  codeSentTo: "We sent a six-digit code to",
  codeLabel: "Code from the email",
  codeFailed: "The code is wrong or has expired",
  codeResend: "Resend the code",
  codeResendIn: "You can ask for a new code in {seconds} s",
  codeResent: "A new code is on its way",
  codeOtherEmail: "Use a different email",
  emailLabel: "Email",
  // --- Account: shared ---
  loggedOut: "You are signed out",
};
