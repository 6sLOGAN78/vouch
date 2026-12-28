/** Reads the words in a picture inside this browser. The picture itself is never uploaded. */
export async function readImage(file: Blob, onProgress: (percent: number) => void): Promise<string> {
  const { createWorker } = await import("tesseract.js");
  const worker = await createWorker("eng", 1, {
    workerPath: "/ocr/worker.min.js",
    corePath: "/ocr/tesseract-core-simd-lstm.wasm.js",
    langPath: "/ocr",
    workerBlobURL: false,
    logger: (m) => { if (m.status === "recognizing text") onProgress(Math.round(m.progress * 100)); },
  });
  try {
    const { data } = await worker.recognize(file);
    return tidy(data.text);
  } finally {
    await worker.terminate();
  }
}

/** Drops the empty lines and stray spaces that picture reading leaves behind. */
export const tidy = (text: string) => text.split("\n").map((l) => l.replace(/\s+/g, " ").trim()).join("\n").replace(/\n{3,}/g, "\n\n").trim();
