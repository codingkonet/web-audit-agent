"use client";
import { clsx } from "clsx";

interface Props {
  score: number;
  size?: "sm" | "lg";
}

export default function ScoreGauge({ score, size = "lg" }: Props) {
  const color =
    score >= 80 ? "text-green-400 border-green-500"
    : score >= 50 ? "text-amber-400 border-amber-500"
    : "text-red-400 border-red-500";

  const bg =
    score >= 80 ? "bg-green-900/20"
    : score >= 50 ? "bg-amber-900/20"
    : "bg-red-900/20";

  const dim = size === "lg" ? "w-28 h-28 text-4xl" : "w-16 h-16 text-xl";

  return (
    <div className={clsx("rounded-full border-4 flex flex-col items-center justify-center font-bold", dim, color, bg)}>
      {score}
      <span className="text-xs font-normal opacity-70">/100</span>
    </div>
  );
}
