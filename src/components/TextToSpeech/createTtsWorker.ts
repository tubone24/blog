// import.meta.url を Jest から隠すため、Worker の生成だけをこのファイルに分けている
export const createTtsWorker = (): Worker =>
  new Worker(new URL("./tts.worker.ts", import.meta.url), { type: "module" });
