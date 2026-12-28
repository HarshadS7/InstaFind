import { useSyncExternalStore } from "react";
import { getAppearance, subscribeAppearance } from "../glass";

/** The look of the glass, kept up to date while it is adjusted. */
export const useAppearance = () => useSyncExternalStore(subscribeAppearance, getAppearance);
