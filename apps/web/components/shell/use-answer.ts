import { useEffect, useState } from "react";
import type { Answer } from "./api";

/** Asks once when the component appears, and again after `retry`. No answer yet means it is still loading. */
export function useAnswer<T>(ask: () => Promise<Answer<T>>) {
  const [answer, setAnswer] = useState<Answer<T>>();
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let wanted = true;
    ask().then((given) => {
      if (wanted) setAnswer(given);
    });
    return () => {
      wanted = false;
    };
  }, [ask, attempt]);

  const retry = () => {
    setAnswer(undefined);
    setAttempt((n) => n + 1);
  };
  return { answer, setAnswer, retry };
}
