import { createWorker, OEM } from "tesseract.js";
import workerPath from "tesseract.js/dist/worker.min.js?url&no-inline";
import corePath from "tesseract.js-core/tesseract-core-lstm.wasm.js?url&no-inline";

export async function recognizeReceipt(
  file: File,
  signal: AbortSignal,
): Promise<string> {
  const bitmap = await createImageBitmap(file);
  const canvas = document.createElement("canvas");
  try {
    if (bitmap.width * bitmap.height > 25_000_000)
      throw new Error("Zdjęcie przekracza 25 MP.");
    const scale = Math.min(1, 2600 / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Przeglądarka nie może odczytać zdjęcia.");
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  } finally {
    bitmap.close();
  }
  signal.throwIfAborted();
  let fail!: (reason: unknown) => void;
  const failure = new Promise<never>((_resolve, reject) => {
    fail = reject;
  });
  const initializing = createWorker("pol", OEM.LSTM_ONLY, {
    workerPath,
    corePath,
    langPath: new URL(import.meta.env.BASE_URL + "ocr", location.origin).href,
    workerBlobURL: false,
    cacheMethod: "none",
    errorHandler: fail,
  });
  const stop = () => fail(signal.reason);
  signal.addEventListener("abort", stop, { once: true });
  try {
    const worker = await Promise.race([initializing, failure]);
    signal.throwIfAborted();
    return (await Promise.race([worker.recognize(canvas), failure])).data.text;
  } finally {
    signal.removeEventListener("abort", stop);
    void initializing.then((worker) => worker.terminate()).catch(() => {});
  }
}
