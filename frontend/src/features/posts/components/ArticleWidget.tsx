"use client";

import dynamic from "next/dynamic";

import type { Locale } from "@/shared/api/types";

/**
 * Реестр интерактивных блоков статьи.
 *
 * Каждый виджет грузится отдельным чанком: их будет несколько десятков, и
 * читатель статьи про градиентный спуск не должен тянуть в браузер разбор
 * ROC-кривой. Серверный рендер при этом не отключается — разметка виджета
 * приезжает вместе со страницей, а скрипт догружается к ней.
 *
 * Параметры приходят из директивы `::: widget` разобранным JSON. Разбирать
 * их — задача самого виджета: только он знает, какие значения имеют смысл, и
 * какими им быть, если автор ничего не указал.
 */

const GradientDescent = dynamic(() =>
  import("./widgets/GradientDescent").then((widget) => widget.GradientDescent),
);

/**
 * Блоки урока о векторах. Их семь, все встречаются в одном материале и делят
 * общий холст, поэтому дробить чанк дальше незачем: читателя, которому нужен
 * ровно один из них, не существует.
 */
const TakeBoard = dynamic(() =>
  import("./widgets/studio/TakeBoard").then((widget) => widget.TakeBoard),
);

const CutBoard = dynamic(() =>
  import("./widgets/studio/CutBoard").then((widget) => widget.CutBoard),
);

const KeysBoard = dynamic(() =>
  import("./widgets/studio/KeysBoard").then((widget) => widget.KeysBoard),
);

const SpeedBoard = dynamic(() =>
  import("./widgets/studio/SpeedBoard").then((widget) => widget.SpeedBoard),
);

const ViewsBoard = dynamic(() =>
  import("./widgets/studio/ViewsBoard").then((widget) => widget.ViewsBoard),
);

const QuizBoard = dynamic(() =>
  import("./widgets/studio/QuizBoard").then((widget) => widget.QuizBoard),
);

const FinalBoard = dynamic(() =>
  import("./widgets/studio/FinalBoard").then((widget) => widget.FinalBoard),
);

/**
 * Блок кода с запуском. Рисует его тот же компонент, что и блоки кода Leo,
 * поэтому чанк общий с панелью, которая и так есть на каждой странице.
 */
const RunnableCode = dynamic(() =>
  import("./widgets/RunnableCode").then((widget) => widget.RunnableCode),
);

/**
 * Доски статьи о метриках. Четыре штуки, все в одном материале и на общей
 * библиотеке расчётов, поэтому дробить чанк дальше незачем — как и у урока
 * о векторах.
 */
const ConfusionBoard = dynamic(() =>
  import("./widgets/metrics/ConfusionBoard").then((widget) => widget.ConfusionBoard),
);

const ThresholdBoard = dynamic(() =>
  import("./widgets/metrics/ThresholdBoard").then((widget) => widget.ThresholdBoard),
);

const RegressionBoard = dynamic(() =>
  import("./widgets/metrics/RegressionBoard").then((widget) => widget.RegressionBoard),
);

const RankingBoard = dynamic(() =>
  import("./widgets/metrics/RankingBoard").then((widget) => widget.RankingBoard),
);

/**
 * Доски статьи о методе k ближайших соседей. Делят один поиск соседей и одно
 * голосование, поэтому едут одним чанком.
 */
const KnnBoard = dynamic(() =>
  import("./widgets/knn/KnnBoard").then((widget) => widget.KnnBoard),
);

const ScalingBoard = dynamic(() =>
  import("./widgets/knn/ScalingBoard").then((widget) => widget.ScalingBoard),
);

const CurseBoard = dynamic(() =>
  import("./widgets/knn/CurseBoard").then((widget) => widget.CurseBoard),
);

const KnnRegressionBoard = dynamic(() =>
  import("./widgets/knn/RegressionBoard").then((widget) => widget.RegressionBoard),
);

/**
 * Доски статьи о градиентном спуске. Делят одно поле линий уровня и одну
 * библиотеку правил шага, поэтому едут одним чанком. Одномерная доска
 * `gradient-descent` осталась отдельной: она старше и ни поля, ни правил не
 * знает.
 */
const LandscapeBoard = dynamic(() =>
  import("./widgets/gd/LandscapeBoard").then((widget) => widget.LandscapeBoard),
);

const OptimizerBoard = dynamic(() =>
  import("./widgets/gd/OptimizerBoard").then((widget) => widget.OptimizerBoard),
);

const BatchBoard = dynamic(() =>
  import("./widgets/gd/BatchBoard").then((widget) => widget.BatchBoard),
);

/**
 * Доски статьи о линейной регрессии. Делят одно решение системы и одну
 * подгонку прямой, поэтому едут одним чанком.
 */
const SquaresBoard = dynamic(() =>
  import("./widgets/lr/SquaresBoard").then((widget) => widget.SquaresBoard),
);

const OutlierBoard = dynamic(() =>
  import("./widgets/lr/OutlierBoard").then((widget) => widget.OutlierBoard),
);

const AnscombeBoard = dynamic(() =>
  import("./widgets/lr/AnscombeBoard").then((widget) => widget.AnscombeBoard),
);

const ConditionBoard = dynamic(() =>
  import("./widgets/lr/ConditionBoard").then((widget) => widget.ConditionBoard),
);

const StoryBoard = dynamic(() =>
  import("./widgets/lr/StoryBoard").then((widget) => widget.StoryBoard),
);

const NormalBoard = dynamic(() =>
  import("./widgets/lr/NormalBoard").then((widget) => widget.NormalBoard),
);

const LrDescentBoard = dynamic(() =>
  import("./widgets/lr/DescentBoard").then((widget) => widget.DescentBoard),
);

const SvdBoard = dynamic(() =>
  import("./widgets/lr/SvdBoard").then((widget) => widget.SvdBoard),
);

const KindsBoard = dynamic(() =>
  import("./widgets/lr/KindsBoard").then((widget) => widget.KindsBoard),
);

/**
 * Интерактивные блоки лаборатории.
 *
 * Тянут за собой редактор, исполнители и Leo — вместе это заметно больше
 * любого рисующего виджета, поэтому загрузка отдельным чанком здесь особенно
 * важна: читатель статьи без заданий этот код не получает вовсе.
 */
const LabExercise = dynamic(() =>
  import("@/features/lab/components/widgets/LabWidgets").then((widget) => widget.LabExerciseWidget),
);

const LabNotebook = dynamic(() =>
  import("@/features/lab/components/widgets/LabWidgets").then((widget) => widget.LabNotebookWidget),
);

const LabConsole = dynamic(() =>
  import("@/features/lab/components/widgets/LabWidgets").then((widget) => widget.LabConsoleWidget),
);

type ArticleWidgetProps = {
  name: string;
  props: Record<string, unknown>;
  locale: Locale;
};

export function ArticleWidget({ name, props, locale }: ArticleWidgetProps) {
  switch (name) {
    case "gradient-descent":
      return <GradientDescent locale={locale} options={props} />;
    case "studio-take":
      return <TakeBoard locale={locale} />;
    case "studio-cut":
      return <CutBoard locale={locale} />;
    case "studio-keys":
      return <KeysBoard locale={locale} />;
    case "studio-speed":
      return <SpeedBoard locale={locale} />;
    case "studio-views":
      return <ViewsBoard locale={locale} />;
    case "studio-quiz":
      return <QuizBoard locale={locale} options={props} />;
    case "studio-final":
      return <FinalBoard locale={locale} />;
    case "runnable-code":
      return <RunnableCode locale={locale} options={props} />;
    case "metrics-confusion":
      return <ConfusionBoard locale={locale} />;
    case "metrics-threshold":
      return <ThresholdBoard locale={locale} />;
    case "metrics-regression":
      return <RegressionBoard locale={locale} />;
    case "metrics-ranking":
      return <RankingBoard locale={locale} />;
    case "knn-board":
      return <KnnBoard locale={locale} />;
    case "knn-scaling":
      return <ScalingBoard locale={locale} />;
    case "knn-curse":
      return <CurseBoard locale={locale} />;
    case "knn-regression":
      return <KnnRegressionBoard locale={locale} />;
    case "gd-landscape":
      return <LandscapeBoard locale={locale} />;
    case "gd-optimizers":
      return <OptimizerBoard locale={locale} />;
    case "gd-batch":
      return <BatchBoard locale={locale} />;
    case "lr-squares":
      return <SquaresBoard locale={locale} />;
    case "lr-outlier":
      return <OutlierBoard locale={locale} />;
    case "lr-anscombe":
      return <AnscombeBoard locale={locale} />;
    case "lr-condition":
      return <ConditionBoard locale={locale} />;
    case "lr-story":
      return <StoryBoard locale={locale} />;
    case "lr-normal":
      return <NormalBoard locale={locale} />;
    case "lr-descent":
      return <LrDescentBoard locale={locale} />;
    case "lr-svd":
      return <SvdBoard locale={locale} />;
    case "lr-kinds":
      return <KindsBoard locale={locale} />;
    case "exercise":
      return <LabExercise locale={locale} options={props} />;
    case "notebook":
      return <LabNotebook locale={locale} options={props} />;
    case "console":
      return <LabConsole locale={locale} options={props} />;
    default:
      // Имя из тела статьи, а реестр — из кода: рассинхрон возможен, и он не
      // повод ронять страницу целиком.
      return null;
  }
}
