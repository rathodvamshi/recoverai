import { createContext, useContext } from "react"

export type DataMode = "LIVE" | "EVALUATION"

export const queryKeys = {
  liveStats: ["live", "queue", "stats"] as const,
  liveOutcomes: ["live", "queue", "outcomes"] as const,
  evaluationMetrics: ["evaluation", "metrics"] as const,
  cases: (mode: DataMode) => ["cases", mode] as const,
}

export const DataModeContext = createContext<{
  dataMode: DataMode
  setDataMode: (mode: DataMode) => void
} | null>(null)

export function useDataMode() {
  const ctx = useContext(DataModeContext)
  if (!ctx) throw new Error("useDataMode must be used within DataModeContext")
  return ctx
}
