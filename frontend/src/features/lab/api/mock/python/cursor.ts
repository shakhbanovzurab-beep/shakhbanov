import { PySyntaxError, type PyToken } from "./lexer";

/** Курсор по токенам учебного Python: где стоим, что впереди, чего ждём. */
export class PyCursor {
  protected position = 0;
  constructor(protected readonly tokens: PyToken[]) {}
  protected get current(): PyToken {
    return this.tokens[this.position];
  }
  protected at(kind: PyToken["kind"], text?: string): boolean {
    const token = this.current;
    return token.kind === kind && (text === undefined || token.text === text);
  }
  protected eat(kind: PyToken["kind"], text?: string): boolean {
    if (!this.at(kind, text)) return false;
    this.position += 1;
    return true;
  }
  protected expect(kind: PyToken["kind"], text?: string): PyToken {
    if (!this.at(kind, text)) {
      const found = this.current.kind === "eof" ? "конец файла" : `«${this.current.text}»`;
      throw new PySyntaxError(`ожидалось ${text ?? kind}, а встретилось ${found}`, this.current.line);
    }
    return this.tokens[this.position++];
  }
}
