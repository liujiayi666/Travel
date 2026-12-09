import {
  HttpAgent,
  type BaseEvent,
  type RunAgentInput,
} from "@ag-ui/client";
import { finalize, type Observable } from "rxjs";

export function createAgentClient(url: string): HttpAgent {
  return new HttpAgent({ url });
}

export function runAgent(
  agent: HttpAgent,
  input: RunAgentInput,
  signal?: AbortSignal,
): Observable<BaseEvent> {
  if (signal?.aborted) {
    throw new DOMException("Aborted", "AbortError");
  }

  const abort = () => agent.abortRun();
  signal?.addEventListener("abort", abort, { once: true });

  return agent.run(input).pipe(
    finalize(() => {
      signal?.removeEventListener("abort", abort);
    }),
  );
}
