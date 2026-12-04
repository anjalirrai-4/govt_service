import en from "./en.json";
import kn from "./kn.json";

export type UiLang = "en" | "kn";
export type UiStrings = typeof en;

export const UI_STRINGS: Record<UiLang, UiStrings> = { en, kn };
