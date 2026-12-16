type RunAbortControl = {
  controller: AbortController;
  flushText?: () => void;
};

const controlsByRunId = new Map<string, RunAbortControl>();

export const createRunAbortController = (runId: string): AbortController => {
  const existingControl = controlsByRunId.get(runId);
  if (existingControl) {
    return existingControl.controller;
  }

  const controller = new AbortController();
  controlsByRunId.set(runId, { controller });
  return controller;
};

export const attachRunStreamFlusher = (runId: string, flushText: () => void): void => {
  const control = controlsByRunId.get(runId);
  if (control) {
    control.flushText = flushText;
  }
};

export const getRunAbortController = (runId: string | null): AbortController | null => {
  if (runId === null) {
    return null;
  }

  return controlsByRunId.get(runId)?.controller ?? null;
};

export const releaseRunAbortController = (runId: string, controller?: AbortController): void => {
  const control = controlsByRunId.get(runId);
  if (!control || (controller && control.controller !== controller)) {
    return;
  }

  controlsByRunId.delete(runId);
};

export const abortRunStream = (runId: string): void => {
  controlsByRunId.get(runId)?.controller.abort();
};

export const flushRunStreamText = (runId: string): void => {
  controlsByRunId.get(runId)?.flushText?.();
};
