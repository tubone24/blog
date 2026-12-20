/**
 * 読み上げの状態
 */
export type SpeechStatus = "idle" | "playing" | "paused" | "loading";

/**
 * TextToSpeechコンポーネントのProps
 */
export interface TextToSpeechProps {
  /** 読み上げるテキスト */
  text: string;
  /** コンポーネントのラベル (アクセシビリティ用) */
  ariaLabel?: string;
}

/**
 * メインスレッドから Worker への合成依頼
 */
export interface WorkerRequest {
  /** 読み上げ 1 回ごとの番号。停止後に届いた古い結果を捨てるのに使う */
  job: number;
  /** チャンクの番号 */
  index: number;
  text: string;
  voice: string;
  speed: number;
}

/**
 * Worker からメインスレッドへの返答
 */
export type WorkerResponse =
  | {
      type: "audio";
      job: number;
      index: number;
      /** 読めないチャンクは null */
      audio: Float32Array | null;
      sampleRate: number;
    }
  | { type: "error"; job: number; message: string };

/**
 * useChibiTtsフックの戻り値
 */
export interface UseChibiTtsReturn {
  /** 現在の状態 */
  status: SpeechStatus;
  /** 読み上げ速度 */
  rate: number;
  /** ブラウザ対応状況 */
  isSupported: boolean;
  /** エラーメッセージ */
  error: string | null;
  /** 読み上げ開始 */
  speak: (text: string) => void;
  /** 一時停止 */
  pause: () => void;
  /** 再開 */
  resume: () => void;
  /** 停止 */
  stop: () => void;
  /** 速度設定 */
  setRate: (rate: number) => void;
}
