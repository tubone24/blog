/// <reference lib="webworker" />
// chibi-tts をメインスレッドから切り離して動かす Web Worker。
// モデルは最初の合成依頼で読み込み、以降は 1 チャンクずつ合成して返す。
import { load, type Speaker } from "chibi-runtime/tts";
import type { WorkerRequest, WorkerResponse } from "./types";

const scope = globalThis as unknown as DedicatedWorkerGlobalScope;

let speakerPromise: Promise<Speaker> | null = null;

const getSpeaker = (): Promise<Speaker> => {
  if (!speakerPromise) {
    speakerPromise = load("chibi-tts").catch((error: unknown) => {
      speakerPromise = null;
      throw error;
    });
  }
  return speakerPromise;
};

const post = (message: WorkerResponse, transfer: Transferable[] = []) => {
  scope.postMessage(message, transfer);
};

scope.onmessage = async (event: MessageEvent<WorkerRequest>) => {
  const { job, index, text, voice, speed } = event.data;

  let speaker: Speaker;
  try {
    speaker = await getSpeaker();
  } catch (error) {
    post({
      type: "error",
      job,
      message: error instanceof Error ? error.message : String(error),
    });
    return;
  }

  try {
    const { audio, sampleRate } = speaker.speak(text, { voice, speed });
    post({ type: "audio", job, index, audio, sampleRate }, [audio.buffer]);
  } catch {
    // 記号だけの行など、読めるところがないチャンクは飛ばす
    post({ type: "audio", job, index, audio: null, sampleRate: 0 });
  }
};
