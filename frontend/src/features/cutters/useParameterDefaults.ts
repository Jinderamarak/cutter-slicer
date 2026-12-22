import { useEffect, useState } from "react";
import { api, errorMessage, type ParameterDefaults } from "../../api/client";

export function useParameterDefaults(onError: (message: string) => void) {
  const [defaults, setDefaults] = useState<ParameterDefaults | null>(null);
  useEffect(() => {
    api.cutterDefaults().then(setDefaults, (e) => onError(errorMessage(e)));
    // Loaded once
  }, []);
  return defaults;
}
