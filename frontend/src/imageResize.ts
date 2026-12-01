function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise<HTMLImageElement>((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("That file isn't a picture this browser can open."));
    img.src = url;
  });
}

function toJpeg(canvas: HTMLCanvasElement, quality: number): Promise<Blob> {
  return new Promise<Blob>((resolve, reject) =>
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("Could not prepare the picture."))),
      "image/jpeg",
      quality,
    ),
  );
}

/**
 * Shrink a photo (of disc spines) so its longest side is at most `maxSide` pixels, keeping its
 * shape, as a JPEG. A 4 MB phone photo comes out at a few hundred KB: quick to upload, and still
 * sharp enough to read the titles on the spines.
 */
export async function shrinkPhoto(file: File, maxSide = 2048): Promise<Blob> {
  const url = URL.createObjectURL(file);
  try {
    const image = await loadImage(url);
    const scale = Math.min(1, maxSide / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.naturalWidth * scale);
    canvas.height = Math.round(image.naturalHeight * scale);
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("This browser can't resize pictures.");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    return await toJpeg(canvas, 0.85);
  } finally {
    URL.revokeObjectURL(url);
  }
}

/**
 * Turn any picture the browser can open into a small square JPEG for a profile picture:
 * crop the middle square, scale it to `size` pixels, compress. A 5 MB phone photo comes out
 * at about 20-40 KB, so uploads are quick and the database stays small.
 */
export async function squareJpeg(file: File, size = 256): Promise<Blob> {
  const url = URL.createObjectURL(file);
  try {
    const image = await loadImage(url);
    const side = Math.min(image.naturalWidth, image.naturalHeight);
    const sx = (image.naturalWidth - side) / 2;
    const sy = (image.naturalHeight - side) / 2;

    const canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("This browser can't resize pictures.");
    // White behind transparent PNGs, since JPEG has no transparency.
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, size, size);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(image, sx, sy, side, side, 0, 0, size, size);

    return await toJpeg(canvas, 0.88);
  } finally {
    URL.revokeObjectURL(url);
  }
}
