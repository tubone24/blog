import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { axe } from "jest-axe";
import TextToSpeech from "./index";

// ReactGA モック
jest.mock("react-ga4", () => ({
  event: jest.fn(),
}));

// Worker 生成をモック (import.meta.url と chibi-runtime を Jest から隠す)
const mockPostMessage = jest.fn();
const mockTerminate = jest.fn();
jest.mock("./createTtsWorker", () => ({
  createTtsWorker: () => ({
    postMessage: mockPostMessage,
    terminate: mockTerminate,
    onmessage: null,
    onerror: null,
  }),
}));

// Web Audio API モック
class MockAudioContext {
  currentTime = 0;

  destination = {};

  resume = jest.fn(() => Promise.resolve());

  suspend = jest.fn(() => Promise.resolve());

  close = jest.fn(() => Promise.resolve());
}

const setSupported = () => {
  Object.defineProperty(window, "AudioContext", {
    value: MockAudioContext,
    writable: true,
    configurable: true,
  });
  Object.defineProperty(window, "isSecureContext", {
    value: true,
    writable: true,
    configurable: true,
  });
  Object.defineProperty(window, "crypto", {
    value: { subtle: {} },
    writable: true,
    configurable: true,
  });
  (global as unknown as { Worker: unknown }).Worker = jest.fn();
};

describe("TextToSpeech", () => {
  beforeAll(() => {
    setSupported();
  });

  beforeEach(() => {
    jest.clearAllMocks();
  });

  describe("レンダリング", () => {
    it("コンポーネントが正しくレンダリングされる", async () => {
      render(<TextToSpeech text="テスト文章" />);

      await waitFor(() => {
        expect(screen.getByTestId("text-to-speech")).toBeInTheDocument();
      });
      expect(screen.getByTestId("play-pause-button")).toBeInTheDocument();
      expect(screen.getByTestId("rate-slider")).toBeInTheDocument();
    });

    it("適切なaria属性を持つ", async () => {
      render(<TextToSpeech text="テスト文章" ariaLabel="カスタムラベル" />);

      await waitFor(() => {
        expect(screen.getByRole("region")).toHaveAttribute(
          "aria-label",
          "カスタムラベル",
        );
      });
    });
  });

  describe("再生コントロール", () => {
    it("再生ボタンクリックでWorkerに合成を依頼する", async () => {
      render(<TextToSpeech text="テスト文章" />);

      await waitFor(() => {
        expect(screen.getByTestId("play-pause-button")).toBeInTheDocument();
      });

      const playButton = screen.getByTestId("play-pause-button");
      fireEvent.click(playButton);

      await waitFor(() => {
        expect(mockPostMessage).toHaveBeenCalledWith(
          expect.objectContaining({ text: "テスト文章", index: 0, speed: 1 }),
        );
      });
      expect(playButton).toHaveAttribute("aria-label", "読み込み中...");
    });
  });

  describe("速度調整", () => {
    it("スライダーで速度を変更できる", async () => {
      render(<TextToSpeech text="テスト文章" />);

      await waitFor(() => {
        expect(screen.getByTestId("rate-slider")).toBeInTheDocument();
      });

      const slider = screen.getByTestId("rate-slider");
      fireEvent.change(slider, { target: { value: "1.5" } });

      expect(screen.getByText("速度: 1.5x")).toBeInTheDocument();
    });

    it("速度のデフォルト値が1.0xである", async () => {
      render(<TextToSpeech text="テスト文章" />);

      await waitFor(() => {
        expect(screen.getByText("速度: 1.0x")).toBeInTheDocument();
      });
    });
  });

  describe("アクセシビリティ", () => {
    it("基本的なアクセシビリティ問題がない", async () => {
      const { container } = render(<TextToSpeech text="テスト文章" />);

      await waitFor(() => {
        expect(screen.getByTestId("text-to-speech")).toBeInTheDocument();
      });

      const results = await axe(container);
      expect(results).toHaveNoViolations();
    });

    it("再生ボタンに適切なaria-labelがある", async () => {
      render(<TextToSpeech text="テスト文章" />);

      await waitFor(() => {
        const playButton = screen.getByTestId("play-pause-button");
        expect(playButton).toHaveAttribute("aria-label", "読み上げ開始");
      });
    });

    it("速度スライダーに適切なaria-labelがある", async () => {
      render(<TextToSpeech text="テスト文章" />);

      await waitFor(() => {
        const slider = screen.getByTestId("rate-slider");
        expect(slider).toHaveAttribute("aria-label", "読み上げ速度");
      });
    });
  });
});

describe("TextToSpeech - ブラウザ非対応時", () => {
  beforeAll(() => {
    setSupported();
    delete (window as unknown as { AudioContext?: unknown }).AudioContext;
  });

  afterAll(() => {
    setSupported();
  });

  it("ブラウザ非対応時は何も表示しない", () => {
    const { container } = render(<TextToSpeech text="テスト文章" />);
    expect(container).toBeEmptyDOMElement();
  });
});
