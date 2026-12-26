/** Словарь интерфейса, раздел: подвал и форма «Есть вопрос». */

export const ru = {
  // Подвал и форма «Есть вопрос».
  supportProject: "Поддержать проект",
  feedbackLink: "Есть вопрос",
  feedbackTitle: "Свяжитесь со мной",
  feedbackLead:
    "Если у вас есть вопрос по материалам блога, по коду из статьи или по совместной работе — напишите. Отвечаю сам, обычно в течение пары дней.",
  feedbackName: "Как вас зовут",
  feedbackNamePlaceholder: "Имя",
  feedbackEmail: "Почта для ответа",
  feedbackMessage: "Вопрос",
  feedbackMessagePlaceholder: "Опишите вопрос своими словами",
  // Согласие — отдельной галочкой, ознакомление с политикой — строкой без
  // галочки: с 01.09.2025 согласие оформляется отдельно от иных сведений,
  // которые подтверждает субъект (ч. 1 ст. 9 152-ФЗ в ред. 156-ФЗ).
  feedbackConsent: "Я даю {consent} на обработку персональных данных",
  feedbackPrivacy: "Как обрабатываются данные — в {privacy}.",
  feedbackSubmit: "Отправить",
  feedbackSending: "Отправляем…",
  feedbackSentTitle: "Вопрос дошёл",
  feedbackSentLead:
    "Копия ушла на указанную почту — на этот же адрес придёт и ответ. Если письма нет, загляните в «Спам».",
  feedbackError: "Отправить не удалось. Проверьте поля и попробуйте ещё раз.",
  feedbackNote: "Файлы приложить нельзя — если нужно передать архив, напишите об этом в вопросе.",
  feedbackAskLeo: "Спросить у Leo",
  feedbackAskLeoNote: "Про материалы блога быстрее ответит помощник — он читал их все.",
} as const;

export const en: Record<keyof typeof ru, string> = {
  supportProject: "Support the project",
  feedbackLink: "Have a question",
  feedbackTitle: "Get in touch",
  feedbackLead:
    "If you have a question about a post, about the code in it, or about working together — write to me. I answer myself, usually within a couple of days.",
  feedbackName: "Your name",
  feedbackNamePlaceholder: "Name",
  feedbackEmail: "Email for the reply",
  feedbackMessage: "Question",
  feedbackMessagePlaceholder: "Describe the question in your own words",
  feedbackConsent: "I give my {consent} to personal data processing",
  feedbackPrivacy: "How the data is handled is set out in the {privacy}.",
  feedbackSubmit: "Send",
  feedbackSending: "Sending…",
  feedbackSentTitle: "Your question has arrived",
  feedbackSentLead:
    "A copy went to the address you gave — the answer will come to the same one. If the email is missing, check the spam folder.",
  feedbackError: "Sending failed. Check the fields and try again.",
  feedbackNote: "Attachments are not accepted — if you need to send an archive, say so in the question.",
  feedbackAskLeo: "Ask Leo",
  feedbackAskLeoNote: "For questions about the posts the assistant is faster — it has read them all.",
};
