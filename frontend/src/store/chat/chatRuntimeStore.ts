import { create } from "zustand";

import { reduceChatRuns } from "./chatRunReducer";
import type { ChatRunCommand, ChatRunCommandResult, ChatRuntimeState } from "./chatRunState";

export interface ChatRuntimeStore extends ChatRuntimeState {
  dispatch: (command: ChatRunCommand) => ChatRunCommandResult;
}

export const useChatRuntimeStore = create<ChatRuntimeStore>((set, get) => ({
  runsById: {},

  dispatch: (command) => {
    const { runsById, result } = reduceChatRuns(get().runsById, command);
    set({ runsById });
    return result;
  },
}));
