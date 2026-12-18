"use client";

import { useEffect, useState } from "react";

export function Countdown({
  until,
  onExpire,
}: {
  until: string;
  onExpire?: () => void;
}) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const left = Math.max(0, new Date(until).getTime() - now);
  useEffect(() => {
    if (left === 0) onExpire?.();
  }, [left, onExpire]);
  const minutes = Math.floor(left / 60000);
  const seconds = Math.floor((left % 60000) / 1000);
  return (
    <span className="font-mono tabular-nums" aria-live="polite">
      {left === 0
        ? "vencida"
        : `${minutes}:${seconds.toString().padStart(2, "0")}`}
    </span>
  );
}
