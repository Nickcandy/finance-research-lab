import { createContext, useContext } from "react";

/**
 * Which radar run the current page shows: "latest" or an archived run ID.
 * Components use it to build links that stay inside the same run.
 */
export const RunContext = createContext<string>("latest");

export function useRunRef(): string {
  return useContext(RunContext);
}

export function eventHref(eventId: string, runRef: string): string {
  return runRef === "latest"
    ? `/events/${eventId}`
    : `/events/${eventId}?run=${encodeURIComponent(runRef)}`;
}

export function stockHref(symbol: string): string {
  return `/stocks/${encodeURIComponent(symbol)}`;
}

export function useEventHref(): (eventId: string) => string {
  const runRef = useRunRef();
  return (eventId: string) => eventHref(eventId, runRef);
}
