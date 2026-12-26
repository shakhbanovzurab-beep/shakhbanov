/** Дерево разбора учебного Python. */

export type PyExpr =
  | { kind: "num"; value: number }
  | { kind: "str"; value: string }
  /** f-строка: чередование текста и выражений в фигурных скобках. */
  | { kind: "fstr"; parts: ({ text: string } | { expr: PyExpr; spec: string | null })[] }
  | { kind: "bool"; value: boolean }
  | { kind: "none" }
  | { kind: "name"; name: string }
  | { kind: "list"; items: PyExpr[] }
  | { kind: "tuple"; items: PyExpr[] }
  | { kind: "dict"; entries: { key: PyExpr; value: PyExpr }[] }
  | { kind: "unary"; op: "-" | "+" | "not"; arg: PyExpr }
  | { kind: "binary"; op: string; left: PyExpr; right: PyExpr }
  | { kind: "compare"; op: string; left: PyExpr; right: PyExpr }
  | { kind: "bool_op"; op: "and" | "or"; left: PyExpr; right: PyExpr }
  | { kind: "call"; callee: PyExpr; args: PyExpr[]; kwargs: { name: string; value: PyExpr }[] }
  | { kind: "attribute"; target: PyExpr; name: string }
  | { kind: "index"; target: PyExpr; index: PyExpr }
  | { kind: "slice"; target: PyExpr; from: PyExpr | null; to: PyExpr | null }
  | { kind: "ternary"; when: PyExpr; then: PyExpr; fallback: PyExpr }
  | { kind: "comprehension"; item: PyExpr; target: PyTarget; source: PyExpr; when: PyExpr | null };

/** Куда присваивают: имя, элемент по индексу, атрибут или распаковка. */
export type PyTarget =
  | { kind: "name"; name: string }
  | { kind: "index"; target: PyExpr; index: PyExpr }
  | { kind: "attribute"; target: PyExpr; name: string }
  | { kind: "tuple"; items: PyTarget[] };

export type PyStatement =
  | { kind: "expr"; expr: PyExpr; line: number }
  | { kind: "assign"; target: PyTarget; value: PyExpr; op: string | null; line: number }
  | { kind: "if"; branches: { when: PyExpr; body: PyStatement[] }[]; fallback: PyStatement[]; line: number }
  | { kind: "for"; target: PyTarget; source: PyExpr; body: PyStatement[]; line: number }
  | { kind: "while"; when: PyExpr; body: PyStatement[]; line: number }
  | { kind: "def"; name: string; params: { name: string; fallback: PyExpr | null }[]; body: PyStatement[]; line: number }
  | { kind: "return"; value: PyExpr | null; line: number }
  | { kind: "break"; line: number }
  | { kind: "continue"; line: number }
  | { kind: "pass"; line: number }
  /** Импорт разбирается и игнорируется: библиотеки подменяет рантайм. */
  | { kind: "import"; module: string; line: number };
