"use client";

import { createContext, useContext, type ReactNode } from "react";
import { answerOf, api, type Answer, type Profile } from "./api";
import { browserTimeZone } from "./time";
import { useAnswer } from "./use-answer";

async function loadProfile(): Promise<Answer<Profile>> {
  const loaded = await answerOf(api.GET("/v1/profile"));
  if (!loaded.data || loaded.data.time_zone !== null) return loaded;
  const detected = await answerOf(api.PATCH("/v1/profile", { body: { time_zone: browserTimeZone() } }));
  // If the browser's zone can't be saved, the profile still works, and Settings lets the person choose one.
  return detected.data ? detected : loaded;
}

type ProfileState = {
  /** Undefined while it is loading. */
  answer: Answer<Profile> | undefined;
  timeZone: string;
  setProfile: (profile: Profile) => void;
  retry: () => void;
};

const ProfileContext = createContext<ProfileState | null>(null);

/** Loads the signed-in person's profile. The first time, it saves the time zone of their browser. */
export function ProfileProvider({ children }: { children: ReactNode }) {
  const { answer, setAnswer, retry } = useAnswer(loadProfile);
  const timeZone = answer?.data?.time_zone ?? browserTimeZone();
  return (
    <ProfileContext value={{ answer, timeZone, setProfile: (data) => setAnswer({ data }), retry }}>
      {children}
    </ProfileContext>
  );
}

export function useProfile(): ProfileState {
  const state = useContext(ProfileContext);
  if (!state) throw new Error("useProfile needs a ProfileProvider around it");
  return state;
}
