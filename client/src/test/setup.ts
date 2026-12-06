import { afterAll, afterEach, beforeAll } from "vitest";
import { server } from "./mswServer";

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class ResizeObserver {
    observe(): void {}
    unobserve(): void {}
    disconnect(): void {}
  };
}

if (typeof HTMLCanvasElement !== "undefined") {
  const noop = (): void => {};
  const emptyMeasure = { width: 24 };
  Object.defineProperty(HTMLCanvasElement.prototype, "getContext", {
    configurable: true,
    value: function getContext(type: string) {
      if (type !== "2d") return null;
      return {
        canvas: this,
        save: noop,
        restore: noop,
        scale: noop,
        rotate: noop,
        translate: noop,
        transform: noop,
        setTransform: noop,
        resetTransform: noop,
        beginPath: noop,
        closePath: noop,
        moveTo: noop,
        lineTo: noop,
        arc: noop,
        rect: noop,
        roundRect: noop,
        fillRect: noop,
        clearRect: noop,
        strokeRect: noop,
        fill: noop,
        stroke: noop,
        clip: noop,
        fillText: noop,
        strokeText: noop,
        measureText: () => emptyMeasure,
        setLineDash: noop,
        getLineDash: () => [],
        createLinearGradient: () => ({ addColorStop: noop }),
        createRadialGradient: () => ({ addColorStop: noop }),
        createPattern: () => null,
        drawImage: noop,
        getImageData: () => ({ data: new Uint8ClampedArray(4), width: 1, height: 1 }),
        putImageData: noop,
      };
    },
  });
}

beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" });
});

afterEach(() => {
  server.resetHandlers();
});

afterAll(() => {
  server.close();
});
