import { SqlSyntaxError, type Token } from "./tokenize";

/** Курсор по токенам учебного SQL: что впереди, что съесть и чем объяснить отказ. */
export class SqlCursor {
  protected position = 0;
  constructor(protected readonly tokens: Token[]) {}
  protected get current(): Token {
    return this.tokens[this.position];
  }
  protected at(...words: string[]): boolean {
    return this.current.kind === "word" && words.includes(this.current.upper);
  }
  protected atPunct(...values: string[]): boolean {
    return this.current.kind === "punct" && values.includes(this.current.text);
  }
  protected next(): Token {
    return this.tokens[this.position++];
  }
  protected eat(...words: string[]): boolean {
    if (!this.at(...words)) return false;
    this.position += 1;
    return true;
  }
  protected eatPunct(...values: string[]): boolean {
    if (!this.atPunct(...values)) return false;
    this.position += 1;
    return true;
  }
  protected expectWord(word: string): void {
    if (!this.eat(word)) this.fail(`ожидалось ${word}`);
  }
  protected expectPunct(value: string): void {
    if (!this.eatPunct(value)) this.fail(`ожидалось «${value}»`);
  }
  protected fail(message: string): never {
    const found = this.current.kind === "eof" ? "конец запроса" : `«${this.current.text}»`;
    throw new SqlSyntaxError(`${message}, а встретилось ${found}`, this.current.at);
  }
  /** Идентификатор: имя таблицы, колонки или псевдонима. */
  protected identifier(): string {
    if (this.current.kind !== "word") this.fail("ожидалось имя");
    return this.next().text;
  }
}
