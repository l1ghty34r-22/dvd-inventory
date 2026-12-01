import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { api } from "../api";
import type { InventoryItem, NewInventoryItem, PhotoScanResult } from "../api";
import { shrinkPhoto } from "../imageResize";

/**
 * Adding discs from a photo, shared by the Add popup and the Explore page: whether the
 * camera button shows, photos left today, reading a photo, and adding the reviewed titles.
 * Put `fileInput` on a hidden <input type="file"> and call `choose()` from the camera button.
 */
export function usePhotoScan(onAdded: (items: InventoryItem[]) => void) {
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [result, setResult] = useState<PhotoScanResult | null>(null);

  const status = useQuery({
    queryKey: ["photo-scan-status"],
    queryFn: api.photoScanStatus,
    staleTime: 60_000,
  });

  const read = useMutation({
    mutationFn: async (file: File) => api.scanPhoto(await shrinkPhoto(file)),
    onSuccess: (scan) => setResult(scan),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: ["photo-scan-status"] }),
  });

  // Adds every ticked title, one after another.
  const addAll = useMutation({
    mutationFn: async (items: NewInventoryItem[]) => {
      const done: InventoryItem[] = [];
      try {
        for (const item of items) done.push(await api.addItem(item));
      } finally {
        // Keep what did get added, even if one failed part way.
        if (done.length) onAdded([...done]);
        void queryClient.invalidateQueries({ queryKey: ["inventory"] });
        void queryClient.invalidateQueries({ queryKey: ["movie-search"] });
        void queryClient.invalidateQueries({ queryKey: ["trending"] });
      }
      return done;
    },
    onSuccess: () => setResult(null),
  });

  function choose() {
    read.reset();
    addAll.reset();
    fileInput.current?.click();
  }

  function fileChosen(file: File | undefined) {
    if (fileInput.current) fileInput.current.value = ""; // so the same photo can be picked again
    if (file) read.mutate(file);
  }

  return {
    enabled: status.data?.enabled ?? false,
    scansLeft: status.data?.scans_left ?? 0,
    dailyLimit: status.data?.daily_limit ?? 0,
    fileInput,
    choose,
    fileChosen,
    read,
    addAll,
    result,
    clear: () => setResult(null),
  };
}
