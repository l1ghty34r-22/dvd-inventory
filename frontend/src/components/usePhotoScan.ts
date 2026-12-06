import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { api } from "../api";
import type { InventoryItem, NewInventoryItem, PhotoScanResult } from "../api";
import { shrinkPhoto } from "../imageResize";

const POLL_EVERY_MS = 1500;
// The server gives up on a job after 5 minutes; the page stops waiting a little before.
const GIVE_UP_AFTER_MS = 4 * 60_000;

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Send the photo, then ask how it's getting on until it's read. The server answers the upload
 * at once with a job id and reads the photo in the background (it takes 10 seconds or more).
 */
async function readPhoto(file: File): Promise<PhotoScanResult> {
  let job = await api.startPhotoScan(await shrinkPhoto(file));
  const deadline = Date.now() + GIVE_UP_AFTER_MS;
  while (job.status === "queued" || job.status === "running") {
    if (Date.now() > deadline) throw new Error("Reading that photo is taking too long. Try again.");
    await wait(POLL_EVERY_MS);
    job = await api.photoScanJob(job.id);
  }
  if (job.status === "failed" || !job.result) {
    throw new Error(job.error ?? "Couldn't read that photo. Try again.");
  }
  return job.result;
}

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
    mutationFn: readPhoto,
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
