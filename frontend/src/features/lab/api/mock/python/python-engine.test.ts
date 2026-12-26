import { describe, expect, it } from "vitest";

import { runPython } from "./runtime";
import { type PyValue } from "./values";

/**
 * Учебный интерпретатор Python: характеризационный набор перед разрезом.
 *
 * Корпус программ покрывает выражения, строки и f-строки, коллекции и их
 * методы, включения, управление потоком, функции, встроенные функции,
 * состояние сессии между запусками и ошибки — синтаксис, имена, типы,
 * индексы, деление на ноль и предел шагов. Снимок фиксирует вывод и ошибку.
 */

const CORPUS = [
  "print(1 + 2 * 3, 7 // 2, 7 % 3, 2 ** 10, 7 / 2, -3)",
  'name = "мир"\nprint(f"привет, {name}!", f"{3.14159:.2f}", f"{42:>6}|", f"{1/3:.1%}")',
  's = "  Данные это нефть  "\nprint(s.strip().lower(), s.upper().strip(), s.split(), "-".join(["a", "b"]), s.replace("нефть", "сила").strip())',
  'w = "привет мир"\nprint(w.title(), w.startswith("при"), w.endswith("ир"), "{} и {}".format(1, 2))',
  'print("абв".count("б"))',
  'print("абв".index("б"))',
  "xs = [5, 3, 8, 1]\nxs.append(9)\nxs.extend([0, 2])\nprint(xs.pop(), xs.pop(0), xs)\nxs.sort()\nprint(xs)\nxs.reverse()\nprint(xs, xs[1:3], xs[-1], len(xs), xs.index(8), xs.count(8))",
  "print([1, 2, 3][::-1])",
  'd = {"a": 1, "b": 2}\nd["c"] = 3\nprint(d, d.get("z", 0), list(d.keys()), list(d.values()), list(d.items()), "a" in d)',
  "t = (1, 2, 3)\nprint(t, t[0], 2 in t, set([1, 1, 2]), sorted(set([3, 1, 3])), len(set('aab')))",
  "print({3, 1, 2})",
  "print([x * x for x in range(6) if x % 2 == 0], [c.upper() for c in 'аб'])",
  "print({k: v for k, v in zip('abc', range(3))})",
  "print(sum([x for x in range(5)]), list(zip([1, 2], ['a', 'b'])))",
  "total = 0\ni = 0\nwhile True:\n    i += 1\n    if i % 2 == 0:\n        continue\n    if i > 9:\n        break\n    total += i\nprint(total, i)",
  "for i, ch in enumerate('abc'):\n    print(i, ch)",
  "for i in range(2):\n    print(i)\nelse:\n    print('конец')",
  "def fib(n):\n    if n < 2:\n        return n\n    return fib(n - 1) + fib(n - 2)\nprint([fib(i) for i in range(10)])",
  "def greet(name, greeting='Привет'):\n    return greeting + ', ' + name\nprint(greet('Анна'), greet('Борис', greeting='Здравствуй'))",
  "print(abs(-2.5), max([3, 7, 1]), min(4, 2, 9), round(2.675, 2), round(7.5), int('12') + 1, float('1.5'), str(10) + '!', bool(0), type(1), type('a'), list(reversed([1, 2, 3])))",
  "orders = [1290, 450, 780, 2340, 990, 310, 1875, 640]\navg = sum(orders) / len(orders)\nprint(round(avg, 2), len([o for o in orders if o > avg]))",
  'text = "данные это новая нефть данные требуют модели модели требуют данные"\ncounts = {}\nfor word in text.split():\n    counts[word] = counts.get(word, 0) + 1\nprint(sorted(counts.items())[:3], max(counts.values()))',
  "print(sorted([3, 1, 2], key=lambda x: -x))",
  "a = None\nb = [1]\nprint(a is None, b is not None, not a, 1 if a else 2, a or 'запас', b and 'есть', 1 < 2 and 2 < 3)",
  "print(1 < 2 < 3)",
  "import math\nx = 3\nx -= 1\nx *= 5\nprint(x)\npass",
  "print('строка один')\nprint('две', 'части', sep='|', end='!\\n')",
  "def f(:\n    pass",
  "print(undefined_name)",
  "print(1 / 0)",
  "print([1, 2][5])",
  'print({"a": 1}["b"])',
  'print(1 + "a")',
  "while True:\n    pass",
];

function run(code: string, globals?: Map<string, PyValue>) {
  const result = runPython(code, [], globals);
  return {
    code,
    stdout: result.stdout,
    error: result.error && { ename: result.error.ename, message: result.error.message, line: result.error.line },
  };
}

describe("учебный Python", () => {
  it("исполняет корпус программ так же, как прежде", () => {
    expect(CORPUS.map((code) => run(code))).toMatchSnapshot();
  });

  it("помнит переменные сессии между запусками и читает ввод", () => {
    const session = new Map<string, PyValue>();
    const first = run("counter = 1\nitems = ['a']", session);
    const second = run("counter += 1\nitems.append('b')\nprint(counter, items)", session);
    const typed = runPython("name = input('Имя: ')\nprint('привет', name)", ["Анна"]);
    expect({ first, second, typed: typed.stdout }).toMatchSnapshot();
  });
});
