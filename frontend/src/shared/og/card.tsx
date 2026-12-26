/**
 * Раскладка социальной карточки.
 *
 * Изображение генерируется, а не лежит файлом: у статей нет обложек, а
 * `twitter:card` объявлял `summary_large_image` — карточку с большой
 * картинкой, которой не существовало. Соцсети и мессенджеры показывали пустое
 * превью на каждый шеринг, а `Article` в разметке терял рекомендованное Google
 * свойство `image`.
 */
export function OgCard({ title, kicker }: { title: string; kicker?: string }) {
  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: "72px 80px",
        background: "#191817",
        color: "#faf9f7",
      }}
    >
      {kicker ? (
        <div style={{ fontSize: 30, letterSpacing: 1, opacity: 0.66 }}>
          {kicker}
        </div>
      ) : (
        <div />
      )}
      <div style={{ fontSize: title.length > 70 ? 60 : 76, lineHeight: 1.1, display: "flex" }}>
        {title}
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 16, fontSize: 30, opacity: 0.8 }}>
        <div style={{ width: 40, height: 6, background: "#c8553d" }} />
        shakhbanov.org
      </div>
    </div>
  );
}
