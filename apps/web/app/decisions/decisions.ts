import type { components } from "@howsure/api-client";
import { answerOf, api } from "@/components/shell/api";

type Schemas = components["schemas"];
export type Decision = Schemas["Decision"];
export type DecisionInShort = Schemas["DecisionInShort"];
export type Option = Schemas["Option"];
export type Criterion = Schemas["Criterion"];
export type AnalysisItem = Schemas["AnalysisItem"];
export type SuggestedCriterion = Schemas["SuggestedCriterion"];

export const categories = ["work", "money", "personal", "people", "other"] as const;
export const levels = ["low", "medium", "high"] as const;
export const reversibilities = ["easy", "hard", "one-way"] as const;
/** Weights and scores. */
export const oneToFive = [1, 2, 3, 4, 5] as const;

export const capitalised = (text: string) => text[0].toUpperCase() + text.slice(1);

/** A calendar date such as "2031-03-10" in words. */
export const showDate = (date: string) =>
  new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(`${date}T00:00:00Z`));

export const listDecisions = () => answerOf(api.GET("/v1/decisions"));

export const addDecision = (body: Schemas["NewDecision"]) => answerOf(api.POST("/v1/decisions", { body }));

// Everything below answers with the whole Decision, except `suggestCriteria`.

export const getDecision = (decision_id: string) =>
  answerOf(api.GET("/v1/decisions/{decision_id}", { params: { path: { decision_id } } }));

export const changeDecision = (decision_id: string, body: Schemas["DecisionChanges"]) =>
  answerOf(api.PATCH("/v1/decisions/{decision_id}", { params: { path: { decision_id } }, body }));

export const addOption = (decision_id: string, body: Schemas["OptionFields"]) =>
  answerOf(api.POST("/v1/decisions/{decision_id}/options", { params: { path: { decision_id } }, body }));

export const changeOption = (decision_id: string, option_id: string, body: Schemas["OptionFields"]) =>
  answerOf(
    api.PATCH("/v1/decisions/{decision_id}/options/{option_id}", {
      params: { path: { decision_id, option_id } },
      body,
    }),
  );

export const deleteOption = (decision_id: string, option_id: string) =>
  answerOf(
    api.DELETE("/v1/decisions/{decision_id}/options/{option_id}", {
      params: { path: { decision_id, option_id } },
    }),
  );

export const addCriterion = (decision_id: string, body: Schemas["CriterionFields"]) =>
  answerOf(api.POST("/v1/decisions/{decision_id}/criteria", { params: { path: { decision_id } }, body }));

export const changeCriterion = (decision_id: string, criterion_id: string, body: Schemas["CriterionFields"]) =>
  answerOf(
    api.PATCH("/v1/decisions/{decision_id}/criteria/{criterion_id}", {
      params: { path: { decision_id, criterion_id } },
      body,
    }),
  );

export const deleteCriterion = (decision_id: string, criterion_id: string) =>
  answerOf(
    api.DELETE("/v1/decisions/{decision_id}/criteria/{criterion_id}", {
      params: { path: { decision_id, criterion_id } },
    }),
  );

export const suggestCriteria = (decision_id: string) =>
  answerOf(api.POST("/v1/decisions/{decision_id}/criteria/suggestions", { params: { path: { decision_id } } }));

export const setScore = (decision_id: string, option_id: string, criterion_id: string, score: number | null) =>
  answerOf(
    api.PUT("/v1/decisions/{decision_id}/scores/{option_id}/{criterion_id}", {
      params: { path: { decision_id, option_id, criterion_id } },
      body: { score },
    }),
  );

export const analyseDecision = (decision_id: string) =>
  answerOf(api.POST("/v1/decisions/{decision_id}/analysis", { params: { path: { decision_id } } }));

export const changeAnalysisItem = (decision_id: string, item_id: string, body: Schemas["AnalysisItemChanges"]) =>
  answerOf(
    api.PATCH("/v1/decisions/{decision_id}/analysis/{item_id}", {
      params: { path: { decision_id, item_id } },
      body,
    }),
  );

export const deleteAnalysisItem = (decision_id: string, item_id: string) =>
  answerOf(
    api.DELETE("/v1/decisions/{decision_id}/analysis/{item_id}", {
      params: { path: { decision_id, item_id } },
    }),
  );
