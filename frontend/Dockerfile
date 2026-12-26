# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS base
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1

# --- Зависимости: слой пересобирается только при правке package-lock ---
FROM base AS deps
COPY package.json package-lock.json ./
RUN npm ci

# --- Сборка ---
FROM base AS builder
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# Адрес сайта нужен на этапе сборки: он попадает в метаданные страниц.
ARG NEXT_PUBLIC_SITE_URL=https://test.shakhbanov.org
ENV NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL
# Адрес API на этапе сборки: страницы, которые можно отдать статикой,
# пререндерятся здесь и обращаются за данными к работающему бэкенду.
# Сборка без него возможна только для полностью динамического сайта.
ARG API_INTERNAL_URL=http://api:8000
ENV API_INTERNAL_URL=$API_INTERNAL_URL
# Список языков нужен именно на сборке: Next вшивает значения NEXT_PUBLIC_* в
# клиентский бандл. Без этого аргумента переменная из окружения контейнера
# доезжала бы только до серверного рендера, и клиент считал бы сайт
# одноязычным — переключатель языка в шапке не появлялся бы вовсе.
ARG NEXT_PUBLIC_ENABLED_LOCALES=ru
ENV NEXT_PUBLIC_ENABLED_LOCALES=$NEXT_PUBLIC_ENABLED_LOCALES
# Источник данных лаборатории: `mock` считает код в браузере, `http` идёт в
# /api/v1/lab. Аргумент нужен именно на сборке — Next вшивает NEXT_PUBLIC_* в
# клиентский бандл, и переменная одного лишь окружения контейнера до браузера
# не доедет. Умолчание `mock`: пока изолированный исполнитель не подключён,
# витрина считает по-настоящему, а не показывает отказ на каждый запуск.
ARG NEXT_PUBLIC_LAB_API=mock
ENV NEXT_PUBLIC_LAB_API=$NEXT_PUBLIC_LAB_API

# Адрес хранилища загруженных файлов. Из него `next.config.ts` выводит
# разрешённый источник картинок: зашитое имя домена однажды разошлось с
# настройкой, и каждый аватар показывался значком сломанной картинки.
ARG NEXT_PUBLIC_MEDIA_BASE_URL=https://cdn.shakhbanov.org
ENV NEXT_PUBLIC_MEDIA_BASE_URL=$NEXT_PUBLIC_MEDIA_BASE_URL

# Site key проверки «я не робот». Переменная не `NEXT_PUBLIC_`: её читает
# серверный компонент, и в браузер она уходит уже значением в разметке. Здесь
# она нужна на случай, когда страница с формой отрисована заранее — тогда ключ
# вмерзает в разметку на сборке, а пустым он делает форму неотправляемой:
# виджета нет, а бэкенд требует токен. Значение то же, что и в окружении
# контейнера; расходиться им неоткуда — источник один.
ARG TURNSTILE_SITE_KEY=
ENV TURNSTILE_SITE_KEY=$TURNSTILE_SITE_KEY
# Счётчик и реклама: пустые на сборке — страницы без них, пока окружение их не задаст.
ARG METRIKA_COUNTER_ID=
ENV METRIKA_COUNTER_ID=$METRIKA_COUNTER_ID
ARG GTM_CONTAINER_ID=
ENV GTM_CONTAINER_ID=$GTM_CONTAINER_ID
ARG RSYA_BLOCK_ID=
ENV RSYA_BLOCK_ID=$RSYA_BLOCK_ID
RUN npm run build

# --- Рантайм: только standalone-выход, без исходников и dev-зависимостей ---
FROM base AS runner
ENV NODE_ENV=production PORT=3000 HOSTNAME=0.0.0.0

RUN addgroup -g 10001 nodejs && adduser -u 10001 -G nodejs -S nextjs

COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/public ./public

USER nextjs
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
    CMD node -e "require('http').get('http://127.0.0.1:3000/',r=>process.exit(r.statusCode<500?0:1)).on('error',()=>process.exit(1))"

CMD ["node", "server.js"]
