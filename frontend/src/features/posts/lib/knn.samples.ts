import { type Sample } from "./knn";

/** Три точки одного класса слева, три другого справа. */
export const DATA: Sample[] = [
  { x: 0, y: 0, label: 0 },
  { x: 1, y: 0, label: 0 },
  { x: 0, y: 1, label: 0 },
  { x: 5, y: 5, label: 1 },
  { x: 6, y: 5, label: 1 },
  { x: 5, y: 6, label: 1 },
];
