import { useState, useEffect, useCallback, useRef } from "react";
import { createTtsWorker } from "../createTtsWorker";
import type {
  SpeechStatus,
  UseChibiTtsReturn,
  WorkerRequest,
  WorkerResponse,
} from "../types";

// 1 回の合成依頼に渡す文字数の目安。短いほど再生開始が早い
const CHUNK_SIZE = 120;
// 再生位置からこの秒数先までを合成済みにしておく
const BUFFER_AHEAD_SECONDS = 20;
// 合成済みの音声を並べるときに、現在時刻から少しだけ後ろにずらす
const SCHEDULE_DELAY_SECONDS = 0.05;
const VOICE = "mio";
const DEFAULT_RATE = 1.0;
const MIN_RATE = 0.5;
const MAX_RATE = 2.0;

type AudioContextConstructor = typeof AudioContext;

const getAudioContextConstructor = (): AudioContextConstructor | undefined => {
  if (typeof window === "undefined") return undefined;
  return (
    window.AudioContext ??
    (window as unknown as { webkitAudioContext?: AudioContextConstructor })
      .webkitAudioContext
  );
};

// テキストを文末で区切り、CHUNK_SIZE 前後のチャンクにまとめる
export const splitIntoChunks = (text: string): string[] => {
  const chunks: string[] = [];
  const sentences = text.split(/([。．.!?！？\n]+)/);

  let currentChunk = "";
  for (const sentence of sentences) {
    if ((currentChunk + sentence).length > CHUNK_SIZE && currentChunk) {
      chunks.push(currentChunk.trim());
      currentChunk = sentence;
    } else {
      currentChunk += sentence;
    }
  }
  if (currentChunk.trim()) {
    chunks.push(currentChunk.trim());
  }
  return chunks.filter((chunk) => chunk.length > 0);
};

/**
 * chibi-tts (ブラウザ内で動く日本語TTS) で記事を読み上げるカスタムフック。
 * 合成は Web Worker、再生は Web Audio API で行い、少し先までを合成しながら流す。
 */
export const useChibiTts = (): UseChibiTtsReturn => {
  const [status, setStatus] = useState<SpeechStatus>("idle");
  const [rate, setRateState] = useState<number>(DEFAULT_RATE);
  const [isSupported, setIsSupported] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const workerRef = useRef<Worker | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const rateRef = useRef<number>(DEFAULT_RATE);
  const statusRef = useRef<SpeechStatus>("idle");
  const jobRef = useRef<number>(0);
  const chunksRef = useRef<string[]>([]);
  const nextIndexRef = useRef<number>(0);
  const inFlightRef = useRef<boolean>(false);
  const nextStartTimeRef = useRef<number>(0);
  const sourcesRef = useRef<Set<AudioBufferSourceNode>>(new Set());

  const updateStatus = useCallback((next: SpeechStatus) => {
    statusRef.current = next;
    setStatus(next);
  }, []);

  // ブラウザ対応チェック (WASM、Worker、Web Audio、モデル検証用の crypto.subtle)
  useEffect(() => {
    const supported =
      typeof window !== "undefined" &&
      typeof WebAssembly === "object" &&
      typeof Worker !== "undefined" &&
      getAudioContextConstructor() !== undefined &&
      window.isSecureContext === true &&
      window.crypto?.subtle !== undefined;
    setIsSupported(supported);
  }, []);

  const stopSources = useCallback(() => {
    const sources = sourcesRef.current;
    sourcesRef.current = new Set();
    sources.forEach((source) => {
      try {
        source.stop();
      } catch {
        // 再生前に止めたものは例外になるが問題ない
      }
    });
    nextStartTimeRef.current = 0;
  }, []);

  const finishIfDone = useCallback(() => {
    if (
      nextIndexRef.current >= chunksRef.current.length &&
      !inFlightRef.current &&
      sourcesRef.current.size === 0 &&
      statusRef.current !== "idle"
    ) {
      chunksRef.current = [];
      nextIndexRef.current = 0;
      updateStatus("idle");
    }
  }, [updateStatus]);

  // 先読みが足りなければ次のチャンクの合成を依頼する
  const requestNext = useCallback(() => {
    const worker = workerRef.current;
    const context = audioContextRef.current;
    if (!worker || !context || inFlightRef.current) return;
    if (nextIndexRef.current >= chunksRef.current.length) return;
    const buffered = nextStartTimeRef.current - context.currentTime;
    if (buffered > BUFFER_AHEAD_SECONDS) return;

    const index = nextIndexRef.current;
    nextIndexRef.current += 1;
    inFlightRef.current = true;
    const request: WorkerRequest = {
      job: jobRef.current,
      index,
      text: chunksRef.current[index],
      voice: VOICE,
      speed: rateRef.current,
    };
    worker.postMessage(request);
  }, []);

  const schedule = useCallback(
    (audio: Float32Array, sampleRate: number) => {
      const context = audioContextRef.current;
      if (!context) return;
      const buffer = context.createBuffer(1, audio.length, sampleRate);
      buffer.getChannelData(0).set(audio);
      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(context.destination);
      const startAt = Math.max(
        nextStartTimeRef.current,
        context.currentTime + SCHEDULE_DELAY_SECONDS,
      );
      source.start(startAt);
      nextStartTimeRef.current = startAt + buffer.duration;
      sourcesRef.current.add(source);
      source.onended = () => {
        // 停止で外したものの onended は無視する
        if (!sourcesRef.current.delete(source)) return;
        requestNext();
        finishIfDone();
      };
    },
    [requestNext, finishIfDone],
  );

  const handleMessage = useCallback(
    (event: MessageEvent<WorkerResponse>) => {
      const message = event.data;
      // 停止や再開始の前に依頼した分は捨てる
      if (message.job !== jobRef.current) return;
      inFlightRef.current = false;

      if (message.type === "error") {
        stopSources();
        chunksRef.current = [];
        nextIndexRef.current = 0;
        setError(`音声モデルの読み込みに失敗しました: ${message.message}`);
        updateStatus("idle");
        return;
      }

      if (message.audio && message.audio.length > 0) {
        schedule(message.audio, message.sampleRate);
        if (statusRef.current === "loading") {
          updateStatus("playing");
        }
      }
      requestNext();
      finishIfDone();
    },
    [schedule, requestNext, finishIfDone, stopSources, updateStatus],
  );

  const getWorker = useCallback((): Worker => {
    if (!workerRef.current) {
      const worker = createTtsWorker();
      worker.onmessage = handleMessage;
      worker.onerror = (event) => {
        setError(`読み上げエラー: ${event.message}`);
        stopSources();
        updateStatus("idle");
      };
      workerRef.current = worker;
    }
    return workerRef.current;
  }, [handleMessage, stopSources, updateStatus]);

  // ページ遷移時のクリーンアップ
  useEffect(() => {
    return () => {
      stopSources();
      workerRef.current?.terminate();
      workerRef.current = null;
      audioContextRef.current?.close().catch(() => undefined);
      audioContextRef.current = null;
    };
  }, [stopSources]);

  const speak = useCallback(
    (text: string) => {
      const AudioContextClass = getAudioContextConstructor();
      if (!isSupported || !AudioContextClass) {
        setError("このブラウザは読み上げ機能に対応していません");
        return;
      }

      // iOS Safari ではクリック中に AudioContext を作らないと音が出ないので、await より前に用意する
      if (!audioContextRef.current) {
        audioContextRef.current = new AudioContextClass();
      }
      audioContextRef.current.resume().catch(() => undefined);

      stopSources();
      setError(null);
      jobRef.current += 1;
      chunksRef.current = splitIntoChunks(text);
      nextIndexRef.current = 0;
      inFlightRef.current = false;

      if (chunksRef.current.length === 0) {
        updateStatus("idle");
        return;
      }

      updateStatus("loading");
      getWorker();
      requestNext();
    },
    [isSupported, stopSources, getWorker, requestNext, updateStatus],
  );

  const pause = useCallback(() => {
    if (audioContextRef.current && statusRef.current === "playing") {
      audioContextRef.current.suspend().catch(() => undefined);
      updateStatus("paused");
    }
  }, [updateStatus]);

  const resume = useCallback(() => {
    if (audioContextRef.current && statusRef.current === "paused") {
      audioContextRef.current.resume().catch(() => undefined);
      updateStatus("playing");
    }
  }, [updateStatus]);

  const stop = useCallback(() => {
    jobRef.current += 1;
    stopSources();
    chunksRef.current = [];
    nextIndexRef.current = 0;
    inFlightRef.current = false;
    // 一時停止中に止めた場合、次の再生のために戻しておく
    audioContextRef.current?.resume().catch(() => undefined);
    updateStatus("idle");
  }, [stopSources, updateStatus]);

  const setRate = useCallback((newRate: number) => {
    const clampedRate = Math.max(MIN_RATE, Math.min(MAX_RATE, newRate));
    rateRef.current = clampedRate;
    setRateState(clampedRate);
  }, []);

  return {
    status,
    rate,
    isSupported,
    error,
    speak,
    pause,
    resume,
    stop,
    setRate,
  };
};
