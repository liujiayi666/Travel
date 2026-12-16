import { describe, expect, it } from "vitest";

import {
  abortRunStream,
  attachRunStreamFlusher,
  createRunAbortController,
  flushRunStreamText,
  getRunAbortController,
  releaseRunAbortController,
} from "./runAbortControllers";

describe("runAbortControllers", () => {
  it("keeps one controller per run and attaches its text flusher", () => {
    const controller = createRunAbortController("run-1");
    let flushed = 0;

    attachRunStreamFlusher("run-1", () => {
      flushed += 1;
    });

    expect(createRunAbortController("run-1")).toBe(controller);
    expect(getRunAbortController("run-1")).toBe(controller);

    flushRunStreamText("run-1");
    abortRunStream("run-1");

    expect(flushed).toBe(1);
    expect(controller.signal.aborted).toBe(true);
    releaseRunAbortController("run-1", controller);
    expect(getRunAbortController("run-1")).toBeNull();
  });

  it("does not release a newer controller for the same run", () => {
    const first = createRunAbortController("run-1");
    releaseRunAbortController("run-1", first);
    const second = createRunAbortController("run-1");

    releaseRunAbortController("run-1", first);

    expect(getRunAbortController("run-1")).toBe(second);
    releaseRunAbortController("run-1", second);
  });
});
