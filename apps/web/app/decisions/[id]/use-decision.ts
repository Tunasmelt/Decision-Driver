import { useCallback, useRef, useState } from "react";
import type { Answer } from "@/components/shell/api";
import { useAnswer } from "@/components/shell/use-answer";
import { analyseDecision, getDecision, type Decision } from "../decisions";

/** Sends a change when its turn comes, and gives what went wrong. `send` may decide then to send nothing. */
export type Save = (
  send: () => Promise<Answer<Decision>> | Answer<Decision> | undefined,
) => Promise<string | undefined>;

/** The Decision as the API last answered it. Changes go one after the other, so the last answer is the newest. */
export function useDecision(id: string) {
  const { answer, setAnswer, retry } = useAnswer(useCallback(() => getDecision(id), [id]));
  const last = useRef<Promise<unknown>>(Promise.resolve());
  const finished = useRef(0);

  const save: Save = (send) => {
    const saved = last.current.then(send).then((given) => {
      finished.current += 1;
      if (given?.data) setAnswer(given);
      return given?.problem;
    });
    last.current = saved;
    return saved;
  };

  /** Takes up to a minute, so it doesn't wait in line, and nothing waits for it. */
  async function analyse(): Promise<string | undefined> {
    const before = finished.current;
    const analysed = await analyseDecision(id);
    if (analysed.problem) return analysed.problem;
    // A change that was saved in the meantime may be missing in this answer.
    const problem = await save(() => (finished.current === before ? analysed : getDecision(id)));
    return problem && "The analysis is saved, but it can’t be shown right now. Reload the page to see it.";
  }

  return { answer, retry, save, analyse };
}

/** For a button or form that saves one thing: whether that is under way, and what went wrong. */
export function useSaving(save: Save) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();

  /** Gives whether it was saved. */
  async function run(send: () => Promise<Answer<Decision>>) {
    if (busy) return false;
    setBusy(true);
    setProblem(undefined);
    const found = await save(send);
    setBusy(false);
    setProblem(found);
    return !found;
  }

  return { busy, problem, setProblem, run };
}

/** For a select that saves what is chosen. It shows the choice while it is being saved, and then what is saved. */
export function useChoice(saved: string, save: Save, send: (value: string) => Promise<Answer<Decision>>) {
  const newest = useRef(0);
  const [chosen, setChosen] = useState<string>();
  const [problem, setProblem] = useState<string>();

  async function choose(value: string) {
    const mine = ++newest.current;
    setChosen(value);
    setProblem(undefined);
    // Arrow keys on a closed select choose every value they pass. Those that wait in line are left out.
    const found = await save(() => (mine === newest.current ? send(value) : undefined));
    if (mine !== newest.current) return;
    setChosen(undefined);
    setProblem(found);
  }

  return { value: chosen ?? saved, busy: chosen !== undefined, problem, choose };
}
