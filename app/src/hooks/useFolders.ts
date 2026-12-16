import { useState } from "react";
import { saveSettings } from "../api/client";
import type { Settings } from "../api/types";
import { pickFolder } from "../shell";

/** Add and remove searched folders. Shared by Settings and the first-run walkthrough. */
export function useFolders(settings: Settings | null, refresh: () => Promise<void>) {
  const [error, setError] = useState<string | null>(null);
  const folders = settings?.folders ?? [];

  const save = async (next: string[]) => {
    try {
      await saveSettings({ folders: next });
      setError(null);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save");
    }
  };

  return {
    folders,
    error,
    add: async () => {
      const picked = await pickFolder();
      if (picked && !folders.includes(picked)) await save([...folders, picked]);
    },
    remove: (folder: string) => save(folders.filter((f) => f !== folder)),
  };
}
